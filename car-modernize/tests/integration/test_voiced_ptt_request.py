from __future__ import annotations

import array
import contextlib
import json
import os
import subprocess
import sys
import time
import uuid
import wave
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parents[2]
GEN_PY_DIR = ROOT_DIR / "gen" / "python"
COMMON_PY_DIR = ROOT_DIR / "libs" / "common_py"

if str(GEN_PY_DIR) not in sys.path:
    sys.path.insert(0, str(GEN_PY_DIR))

try:
    import grpc
except ImportError:  # pragma: no cover
    grpc = None


def _build_env() -> dict[str, str]:
    env = os.environ.copy()
    existing_python_path = env.get("PYTHONPATH", "")
    base = f"{ROOT_DIR}:{COMMON_PY_DIR}:{GEN_PY_DIR}"
    env["PYTHONPATH"] = f"{base}:{existing_python_path}" if existing_python_path else base
    return env


def _wait_for_socket(proc: subprocess.Popen[str], socket_path: Path, timeout_s: float) -> None:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        if socket_path.exists():
            return
        if proc.poll() is not None:
            stdout, stderr = proc.communicate(timeout=2)
            raise AssertionError(f"process exited early\nstdout={stdout}\nstderr={stderr}")
        time.sleep(0.05)
    raise AssertionError(f"Timed out waiting for socket: {socket_path}")


def _terminate_process(proc: subprocess.Popen[str]) -> None:
    proc.terminate()
    try:
        proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=3)


@pytest.mark.skipif(grpc is None, reason="grpc deps not installed")
def test_voiced_ptt_request_gates_and_dispatches(tmp_path: Path) -> None:
    unique = uuid.uuid4().hex[:8]
    diagd_socket = Path("/tmp") / f"retrocar-diagd-{unique}.sock"
    lighting_socket = Path("/tmp") / f"retrocar-lighting-{unique}.sock"
    voiced_socket = Path("/tmp") / f"retrocar-voiced-{unique}.sock"

    diagd_config = tmp_path / "diagd.json"
    lighting_config = tmp_path / "lightingd.json"
    voiced_config = tmp_path / "voiced.json"
    ptt_request = tmp_path / "ptt_request.json"
    ptt_result = tmp_path / "ptt_result.json"
    voice_response = tmp_path / "voice_response.json"
    wav_path = tmp_path / "ptt.wav"
    transcript_path = tmp_path / "ptt.txt"

    diagd_config.write_text("{}", encoding="utf-8")
    lighting_config.write_text("{}", encoding="utf-8")
    voiced_config.write_text(
        '{"ptt_poll_interval_s": 0.05, "ptt_rms_threshold": 100.0}',
        encoding="utf-8",
    )

    samples = array.array("h", [1500] * 1600)
    with wave.open(str(wav_path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(16000)
        wav_file.writeframes(samples.tobytes())
    transcript_path.write_text("set lights to blue at 20 percent", encoding="utf-8")

    diagd_proc = subprocess.Popen(
        [
            sys.executable,
            str(ROOT_DIR / "services" / "diagd" / "main.py"),
            "--config",
            str(diagd_config),
            "--heartbeat-path",
            str(tmp_path / "diagd.heartbeat"),
            "--grpc-socket",
            str(diagd_socket),
            "--health-snapshot",
            str(tmp_path / "health_snapshot.json"),
        ],
        env=_build_env(),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    lighting_proc = subprocess.Popen(
        [
            sys.executable,
            str(ROOT_DIR / "services" / "lightingd" / "main.py"),
            "--config",
            str(lighting_config),
            "--heartbeat-path",
            str(tmp_path / "lightingd.heartbeat"),
            "--health-socket",
            str(diagd_socket),
            "--grpc-socket",
            str(lighting_socket),
        ],
        env=_build_env(),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    voiced_proc = subprocess.Popen(
        [
            sys.executable,
            str(ROOT_DIR / "services" / "voiced" / "main.py"),
            "--config",
            str(voiced_config),
            "--heartbeat-path",
            str(tmp_path / "voiced.heartbeat"),
            "--health-socket",
            str(diagd_socket),
            "--grpc-socket",
            str(voiced_socket),
            "--ptt-request-json",
            str(ptt_request),
            "--ptt-result-json",
            str(ptt_result),
            "--voice-response-json",
            str(voice_response),
            "--lighting-socket",
            str(lighting_socket),
        ],
        env=_build_env(),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    try:
        _wait_for_socket(diagd_proc, diagd_socket, timeout_s=8)
        _wait_for_socket(lighting_proc, lighting_socket, timeout_s=8)
        _wait_for_socket(voiced_proc, voiced_socket, timeout_s=8)

        ptt_request.write_text(
            json.dumps(
                {
                    "wav_path": str(wav_path),
                    "require_speech": True,
                }
            ),
            encoding="utf-8",
        )

        deadline = time.time() + 8
        payload: dict[str, object] | None = None
        while time.time() < deadline:
            if ptt_result.exists():
                payload = json.loads(ptt_result.read_text(encoding="utf-8"))
                if bool(payload.get("ok", False)):
                    break
            time.sleep(0.1)

        assert payload is not None, "ptt result was never produced"
        assert payload.get("ok") is True
        assert payload.get("speech_detected") is True
        assert payload.get("stt_backend") == "mock"
        assert payload.get("stt_source") == "sidecar"
        assert payload.get("dispatch_target") == "lightingd"
        assert voice_response.exists()
        response_payload = json.loads(voice_response.read_text(encoding="utf-8"))
        assert response_payload.get("tts_backend") == "mock"
        assert response_payload.get("tts_ok") is True
    finally:
        _terminate_process(voiced_proc)
        _terminate_process(lighting_proc)
        _terminate_process(diagd_proc)
        with contextlib.suppress(FileNotFoundError):
            diagd_socket.unlink()
        with contextlib.suppress(FileNotFoundError):
            lighting_socket.unlink()
        with contextlib.suppress(FileNotFoundError):
            voiced_socket.unlink()


@pytest.mark.skipif(grpc is None, reason="grpc deps not installed")
def test_voiced_ptt_request_rejects_when_mic_muted(tmp_path: Path) -> None:
    unique = uuid.uuid4().hex[:8]
    diagd_socket = Path("/tmp") / f"retrocar-diagd-{unique}.sock"
    voiced_socket = Path("/tmp") / f"retrocar-voiced-{unique}.sock"

    diagd_config = tmp_path / "diagd.json"
    voiced_config = tmp_path / "voiced.json"
    ptt_request = tmp_path / "ptt_request.json"
    ptt_result = tmp_path / "ptt_result.json"

    diagd_config.write_text("{}", encoding="utf-8")
    voiced_config.write_text(
        '{"ptt_poll_interval_s": 0.05, "mic_muted": true}',
        encoding="utf-8",
    )

    diagd_proc = subprocess.Popen(
        [
            sys.executable,
            str(ROOT_DIR / "services" / "diagd" / "main.py"),
            "--config",
            str(diagd_config),
            "--heartbeat-path",
            str(tmp_path / "diagd.heartbeat"),
            "--grpc-socket",
            str(diagd_socket),
            "--health-snapshot",
            str(tmp_path / "health_snapshot.json"),
        ],
        env=_build_env(),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    voiced_proc = subprocess.Popen(
        [
            sys.executable,
            str(ROOT_DIR / "services" / "voiced" / "main.py"),
            "--config",
            str(voiced_config),
            "--heartbeat-path",
            str(tmp_path / "voiced.heartbeat"),
            "--health-socket",
            str(diagd_socket),
            "--grpc-socket",
            str(voiced_socket),
            "--ptt-request-json",
            str(ptt_request),
            "--ptt-result-json",
            str(ptt_result),
        ],
        env=_build_env(),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    try:
        _wait_for_socket(diagd_proc, diagd_socket, timeout_s=8)
        _wait_for_socket(voiced_proc, voiced_socket, timeout_s=8)

        ptt_request.write_text(
            json.dumps({"utterance": "open lighting", "require_speech": False}),
            encoding="utf-8",
        )

        deadline = time.time() + 8
        payload: dict[str, object] | None = None
        while time.time() < deadline:
            if ptt_result.exists():
                payload = json.loads(ptt_result.read_text(encoding="utf-8"))
                break
            time.sleep(0.1)

        assert payload is not None, "ptt result was never produced"
        assert payload.get("ok") is False
        assert payload.get("error") == "mic_muted"
        assert payload.get("mic_muted") is True
    finally:
        _terminate_process(voiced_proc)
        _terminate_process(diagd_proc)
        with contextlib.suppress(FileNotFoundError):
            diagd_socket.unlink()
        with contextlib.suppress(FileNotFoundError):
            voiced_socket.unlink()
