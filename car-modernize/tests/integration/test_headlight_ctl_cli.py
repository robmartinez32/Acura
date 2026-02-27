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
def test_headlight_ctl_cli_command_and_status(tmp_path: Path) -> None:
    unique = uuid.uuid4().hex[:8]
    diagd_socket = Path("/tmp") / f"retrocar-diagd-{unique}.sock"
    headlight_socket = Path("/tmp") / f"retrocar-headlight-{unique}.sock"

    diagd_config = tmp_path / "diagd.json"
    headlight_config = tmp_path / "headlightd.json"
    diagd_config.write_text("{}", encoding="utf-8")
    headlight_config.write_text(
        json.dumps(
            {
                "tick_interval_s": 0.05,
                "headlight_move_timeout_s": 0.8,
                "headlight_simulate_limit_switches": True,
                "headlight_simulated_move_duration_s": 0.08,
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

    headlight_proc = subprocess.Popen(
        [
            sys.executable,
            str(ROOT_DIR / "services" / "headlightd" / "main.py"),
            "--config",
            str(headlight_config),
            "--heartbeat-path",
            str(tmp_path / "headlightd.heartbeat"),
            "--health-socket",
            str(diagd_socket),
            "--grpc-socket",
            str(headlight_socket),
        ],
        env=_build_env(),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    try:
        _wait_for_socket(diagd_proc, diagd_socket, timeout_s=8)
        _wait_for_socket(headlight_proc, headlight_socket, timeout_s=8)

        command_result = subprocess.run(
            [
                sys.executable,
                str(ROOT_DIR / "scripts" / "headlight_ctl.py"),
                "--socket",
                str(headlight_socket),
                "command",
                "--action",
                "up",
                "--user-initiated",
                "true",
                "--bypass-automation",
                "false",
            ],
            check=False,
            capture_output=True,
            text=True,
            env=_build_env(),
        )
        assert command_result.returncode == 0, command_result.stderr
        command_payload = json.loads(command_result.stdout)
        assert command_payload["ok"] is True
        assert command_payload["state"] in {"MOVING_UP", "UP"}

        status_result = subprocess.run(
            [
                sys.executable,
                str(ROOT_DIR / "scripts" / "headlight_ctl.py"),
                "--socket",
                str(headlight_socket),
                "status",
            ],
            check=False,
            capture_output=True,
            text=True,
            env=_build_env(),
        )
        assert status_result.returncode == 0, status_result.stderr
        status_payload = json.loads(status_result.stdout)
        assert status_payload["ok"] is True
        assert status_payload["state"] in {"MOVING_UP", "UP"}
        assert status_payload["fault_active"] is False
    finally:
        _terminate_process(headlight_proc)
        _terminate_process(diagd_proc)
        with contextlib.suppress(FileNotFoundError):
            diagd_socket.unlink()
        with contextlib.suppress(FileNotFoundError):
            headlight_socket.unlink()
