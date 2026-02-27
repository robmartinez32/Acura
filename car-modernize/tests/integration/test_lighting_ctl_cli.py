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
def test_lighting_ctl_cli_set_and_get_status(tmp_path: Path) -> None:
    unique = uuid.uuid4().hex[:8]
    diagd_socket = Path("/tmp") / f"retrocar-diagd-{unique}.sock"
    lighting_socket = Path("/tmp") / f"retrocar-lighting-{unique}.sock"

    telemetry_snapshot = tmp_path / "telemetry_snapshot.json"
    telemetry_snapshot.write_text(
        json.dumps({"vehicle_speed_mps": {"value": 0.0}}),
        encoding="utf-8",
    )

    diagd_config = tmp_path / "diagd.json"
    lighting_config = tmp_path / "lightingd.json"
    diagd_config.write_text("{}", encoding="utf-8")
    lighting_config.write_text(
        json.dumps(
            {
                "tick_interval_s": 0.2,
                "rgb_transport_backend": "loopback",
                "rgb_watchdog_timeout_s": 0.8,
            }
        ),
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
            "--telemetry-snapshot-json",
            str(telemetry_snapshot),
        ],
        env=_build_env(),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    try:
        _wait_for_socket(diagd_proc, diagd_socket, timeout_s=8)
        _wait_for_socket(lighting_proc, lighting_socket, timeout_s=8)

        set_result = subprocess.run(
            [
                sys.executable,
                str(ROOT_DIR / "scripts" / "lighting_ctl.py"),
                "--socket",
                str(lighting_socket),
                "set-mode",
                "--preset-id",
                "cli-static",
                "--mode",
                "static",
                "--r",
                "12",
                "--g",
                "34",
                "--b",
                "56",
                "--brightness",
                "0.30",
                "--allow-while-driving",
                "false",
            ],
            check=False,
            capture_output=True,
            text=True,
            env=_build_env(),
        )
        assert set_result.returncode == 0, set_result.stderr
        set_payload = json.loads(set_result.stdout)
        assert set_payload["ok"] is True
        assert set_payload["mode"] == "LIGHTING_MODE_STATIC"
        assert set_payload["r"] == 12
        assert set_payload["g"] == 34
        assert set_payload["b"] == 56
        assert pytest.approx(set_payload["brightness"], abs=0.001) == 0.3

        get_result = subprocess.run(
            [
                sys.executable,
                str(ROOT_DIR / "scripts" / "lighting_ctl.py"),
                "--socket",
                str(lighting_socket),
                "get-status",
            ],
            check=False,
            capture_output=True,
            text=True,
            env=_build_env(),
        )
        assert get_result.returncode == 0, get_result.stderr
        get_payload = json.loads(get_result.stdout)
        assert get_payload["ok"] is True
        assert get_payload["mode"] == "LIGHTING_MODE_STATIC"
        assert get_payload["preset_id"] == "cli-static"
    finally:
        _terminate_process(lighting_proc)
        _terminate_process(diagd_proc)
        with contextlib.suppress(FileNotFoundError):
            diagd_socket.unlink()
        with contextlib.suppress(FileNotFoundError):
            lighting_socket.unlink()
