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
def test_lighting_blocks_unsafe_mode_while_vehicle_is_moving(tmp_path: Path) -> None:
    unique = uuid.uuid4().hex[:8]
    diagd_socket = Path("/tmp") / f"retrocar-diagd-{unique}.sock"
    lighting_socket = Path("/tmp") / f"retrocar-lighting-{unique}.sock"

    telemetry_snapshot = tmp_path / "telemetry_snapshot.json"
    telemetry_snapshot.write_text(
        json.dumps({"vehicle_speed_mps": {"value": 6.0}}),
        encoding="utf-8",
    )

    diagd_config = tmp_path / "diagd.json"
    lighting_config = tmp_path / "lightingd.json"
    diagd_config.write_text("{}", encoding="utf-8")
    lighting_config.write_text(
        json.dumps(
            {
                "tick_interval_s": 0.2,
                "driving_speed_threshold_mps": 1.0,
                "safe_mode_brightness_cap": 0.2,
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

        channel = grpc.insecure_channel(f"unix://{lighting_socket}")
        try:
            lighting_stub = vehicle_pb2_grpc.LightingServiceStub(channel)
            health_stub = vehicle_pb2_grpc.HealthServiceStub(channel)
            status = lighting_stub.SetMode(
                vehicle_pb2.LightingCommand(
                    preset_id="rainbow-drive",
                    r=200,
                    g=150,
                    b=40,
                    brightness=0.9,
                    mode=vehicle_pb2.LIGHTING_MODE_RAINBOW,
                    allowed_while_driving=False,
                ),
                timeout=3.0,
            )
            health = health_stub.GetHealth(vehicle_pb2.Empty(), timeout=3.0)
        finally:
            channel.close()

        assert int(status.active_command.mode) == int(vehicle_pb2.LIGHTING_MODE_STATIC)
        assert float(status.active_command.brightness) == pytest.approx(0.2, abs=0.01)
        assert bool(status.unsafe_mode_enabled) is False
        assert any(detail == "last_safety_override=True" for detail in health.details)
    finally:
        _terminate_process(lighting_proc)
        _terminate_process(diagd_proc)
        with contextlib.suppress(FileNotFoundError):
            diagd_socket.unlink()
        with contextlib.suppress(FileNotFoundError):
            lighting_socket.unlink()
