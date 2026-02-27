from __future__ import annotations

import contextlib
import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parents[2]
GEN_PY_DIR = ROOT_DIR / "gen" / "python"
COMMON_PY_DIR = ROOT_DIR / "libs" / "common_py"

if str(GEN_PY_DIR) not in sys.path:
    sys.path.insert(0, str(GEN_PY_DIR))

try:
    import grpc
    import vehicle_pb2  # type: ignore[import-not-found]
    import vehicle_pb2_grpc  # type: ignore[import-not-found]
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
def test_voiced_dispatches_lighting_intent_to_lightingd(tmp_path: Path) -> None:
    unique = uuid.uuid4().hex[:8]
    diagd_socket = Path("/tmp") / f"retrocar-diagd-{unique}.sock"
    lighting_socket = Path("/tmp") / f"retrocar-lighting-{unique}.sock"
    voiced_socket = Path("/tmp") / f"retrocar-voiced-{unique}.sock"

    diagd_config = tmp_path / "diagd.json"
    lighting_config = tmp_path / "lightingd.json"
    voiced_config = tmp_path / "voiced.json"
    intent_request = tmp_path / "voice_request.json"
    intent_result = tmp_path / "voice_result.json"

    diagd_config.write_text("{}", encoding="utf-8")
    lighting_config.write_text("{}", encoding="utf-8")
    voiced_config.write_text('{"intent_poll_interval_s": 0.05}', encoding="utf-8")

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
            "--intent-request-json",
            str(intent_request),
            "--intent-result-json",
            str(intent_result),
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

        intent_request.write_text(
            json.dumps(
                {
                    "intent_name": "lighting.set",
                    "slots": {"color": "cyan", "brightness_pct": "35"},
                }
            ),
            encoding="utf-8",
        )

        deadline = time.time() + 8
        payload: dict[str, object] | None = None
        while time.time() < deadline:
            if intent_result.exists():
                payload = json.loads(intent_result.read_text(encoding="utf-8"))
                if bool(payload.get("ok", False)):
                    break
            time.sleep(0.1)

        assert payload is not None, "voice result was never produced"
        assert payload.get("ok") is True
        assert payload.get("dispatch_target") == "lightingd"
        assert payload.get("intent_name") == "lighting.set"

        channel = grpc.insecure_channel(f"unix://{lighting_socket}")
        try:
            stub = vehicle_pb2_grpc.LightingServiceStub(channel)
            status = stub.GetStatus(vehicle_pb2.Empty(), timeout=2.0)
        finally:
            channel.close()

        assert int(status.active_command.r) == 0
        assert int(status.active_command.g) == 255
        assert int(status.active_command.b) == 255
        assert float(status.active_command.brightness) == pytest.approx(0.35, abs=0.01)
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

