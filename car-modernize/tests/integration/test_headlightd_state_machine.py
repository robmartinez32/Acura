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


def _terminate_process(proc: subprocess.Popen[str]) -> tuple[str, str]:
    proc.terminate()
    try:
        stdout, stderr = proc.communicate(timeout=3)
    except subprocess.TimeoutExpired:
        proc.kill()
        stdout, stderr = proc.communicate(timeout=3)
    return stdout, stderr


def _write_logs(
    *,
    test_name: str,
    diagd_stdout: str,
    diagd_stderr: str,
    headlight_stdout: str,
    headlight_stderr: str,
) -> None:
    artifact_dir = os.environ.get("RETROCAR_HEADLIGHT_HIL_LOG_DIR")
    if not artifact_dir:
        return
    artifact_path = Path(artifact_dir)
    artifact_path.mkdir(parents=True, exist_ok=True)
    (artifact_path / f"{test_name}-diagd.stdout.log").write_text(diagd_stdout, encoding="utf-8")
    (artifact_path / f"{test_name}-diagd.stderr.log").write_text(diagd_stderr, encoding="utf-8")
    (artifact_path / f"{test_name}-headlightd.stdout.log").write_text(
        headlight_stdout, encoding="utf-8"
    )
    (artifact_path / f"{test_name}-headlightd.stderr.log").write_text(
        headlight_stderr, encoding="utf-8"
    )


@pytest.mark.skipif(grpc is None, reason="grpc deps not installed")
def test_headlightd_state_machine_enforces_override_and_faults(tmp_path: Path) -> None:
    unique = uuid.uuid4().hex[:8]
    diagd_socket = Path("/tmp") / f"retrocar-diagd-{unique}.sock"
    headlight_socket = Path("/tmp") / f"retrocar-headlight-{unique}.sock"

    diagd_config = tmp_path / "diagd.json"
    headlight_config = tmp_path / "headlightd.json"
    diagd_config.write_text("{}", encoding="utf-8")
    headlight_config.write_text(
        json.dumps(
            {
                "tick_interval_s": 0.1,
                "headlight_move_timeout_s": 0.8,
                "headlight_simulate_limit_switches": True,
                "headlight_simulated_move_duration_s": 0.1,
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

        channel = grpc.insecure_channel(f"unix://{headlight_socket}")
        try:
            stub = vehicle_pb2_grpc.HeadlightServiceStub(channel)

            up_status = stub.Command(
                vehicle_pb2.HeadlightCommand(
                    action=vehicle_pb2.HEADLIGHT_ACTION_UP,
                    user_initiated=True,
                    bypass_automation=False,
                ),
                timeout=3.0,
            )
            assert up_status.state in {"MOVING_UP", "UP"}

            deadline = time.time() + 4.0
            settled_state = ""
            while time.time() < deadline:
                status = stub.Status(vehicle_pb2.Empty(), timeout=3.0)
                settled_state = status.state
                if settled_state == "UP":
                    break
                time.sleep(0.05)
            assert settled_state == "UP"

            override_status = stub.Command(
                vehicle_pb2.HeadlightCommand(
                    action=vehicle_pb2.HEADLIGHT_ACTION_UNSPECIFIED,
                    bypass_automation=True,
                ),
                timeout=3.0,
            )
            assert override_status.state == "OEM_OVERRIDE"
            assert override_status.oem_override_active is True

            blocked_status = stub.Command(
                vehicle_pb2.HeadlightCommand(
                    action=vehicle_pb2.HEADLIGHT_ACTION_DOWN,
                    user_initiated=True,
                    bypass_automation=False,
                ),
                timeout=3.0,
            )
            assert blocked_status.state in {"MOVING_DOWN", "DOWN"}
            assert blocked_status.oem_override_active is False

            fault_status = stub.Command(
                vehicle_pb2.HeadlightCommand(
                    action=vehicle_pb2.HEADLIGHT_ACTION_FLASH,
                    user_initiated=False,
                    bypass_automation=False,
                ),
                timeout=3.0,
            )
            assert fault_status.fault_active is True
            assert fault_status.fault_code == "FLASH_REQUIRES_USER"
        finally:
            channel.close()
    finally:
        headlight_stdout, headlight_stderr = _terminate_process(headlight_proc)
        diagd_stdout, diagd_stderr = _terminate_process(diagd_proc)
        _write_logs(
            test_name="state-machine",
            diagd_stdout=diagd_stdout,
            diagd_stderr=diagd_stderr,
            headlight_stdout=headlight_stdout,
            headlight_stderr=headlight_stderr,
        )
        with contextlib.suppress(FileNotFoundError):
            diagd_socket.unlink()
        with contextlib.suppress(FileNotFoundError):
            headlight_socket.unlink()


@pytest.mark.skipif(grpc is None, reason="grpc deps not installed")
def test_headlightd_enters_fault_on_move_timeout(tmp_path: Path) -> None:
    unique = uuid.uuid4().hex[:8]
    diagd_socket = Path("/tmp") / f"retrocar-diagd-{unique}.sock"
    headlight_socket = Path("/tmp") / f"retrocar-headlight-{unique}.sock"

    diagd_config = tmp_path / "diagd-timeout.json"
    headlight_config = tmp_path / "headlightd-timeout.json"
    diagd_config.write_text("{}", encoding="utf-8")
    headlight_config.write_text(
        json.dumps(
            {
                "tick_interval_s": 0.05,
                "headlight_move_timeout_s": 0.2,
                "headlight_simulate_limit_switches": False,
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
            str(tmp_path / "diagd-timeout.heartbeat"),
            "--grpc-socket",
            str(diagd_socket),
            "--health-snapshot",
            str(tmp_path / "health-timeout_snapshot.json"),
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
            str(tmp_path / "headlightd-timeout.heartbeat"),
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

        channel = grpc.insecure_channel(f"unix://{headlight_socket}")
        try:
            stub = vehicle_pb2_grpc.HeadlightServiceStub(channel)
            stub.Command(
                vehicle_pb2.HeadlightCommand(
                    action=vehicle_pb2.HEADLIGHT_ACTION_UP,
                    user_initiated=True,
                    bypass_automation=False,
                ),
                timeout=3.0,
            )

            deadline = time.time() + 4.0
            fault_code = ""
            fault_active = False
            while time.time() < deadline:
                status = stub.Status(vehicle_pb2.Empty(), timeout=3.0)
                fault_active = status.fault_active
                fault_code = status.fault_code
                if fault_active:
                    break
                time.sleep(0.05)

            assert fault_active is True
            assert fault_code == "MOVE_TIMEOUT"
        finally:
            channel.close()
    finally:
        headlight_stdout, headlight_stderr = _terminate_process(headlight_proc)
        diagd_stdout, diagd_stderr = _terminate_process(diagd_proc)
        _write_logs(
            test_name="move-timeout",
            diagd_stdout=diagd_stdout,
            diagd_stderr=diagd_stderr,
            headlight_stdout=headlight_stdout,
            headlight_stderr=headlight_stderr,
        )
        with contextlib.suppress(FileNotFoundError):
            diagd_socket.unlink()
        with contextlib.suppress(FileNotFoundError):
            headlight_socket.unlink()
