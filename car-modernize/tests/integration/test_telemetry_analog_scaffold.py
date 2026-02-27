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


@pytest.mark.skipif(grpc is None, reason="grpc stubs/deps not installed")
def test_telemetryd_analog_scaffold_emits_engine_fields(tmp_path: Path) -> None:
    unique = uuid.uuid4().hex[:8]
    diagd_socket = Path("/tmp") / f"retrocar-diagd-{unique}.sock"
    telemetry_socket = Path("/tmp") / f"retrocar-telemetry-{unique}.sock"
    snapshot_json = tmp_path / "telemetry_snapshot.json"
    calibration_path = tmp_path / "analog_calibration.json"
    calibration_path.write_text(
        '{"rpm_scale": 1.02, "coolant_offset_c": 1.5, "fuel_offset_pct": -1.0}',
        encoding="utf-8",
    )

    diagd_config = tmp_path / "diagd.json"
    telemetry_config = tmp_path / "telemetryd.json"
    diagd_config.write_text("{}", encoding="utf-8")
    telemetry_config.write_text(
        json.dumps(
            {
                "tick_interval_s": 0.05,
                "stream_interval_s": 0.05,
                "enable_simulated_sources": False,
                "enable_simulated_analog_frontend": True,
                "simulated_analog_interval_s": 0.05,
                "analog_calibration_path": str(calibration_path),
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

    telemetry_proc = subprocess.Popen(
        [
            sys.executable,
            str(ROOT_DIR / "services" / "telemetryd" / "main.py"),
            "--config",
            str(telemetry_config),
            "--heartbeat-path",
            str(tmp_path / "telemetryd.heartbeat"),
            "--health-socket",
            str(diagd_socket),
            "--grpc-socket",
            str(telemetry_socket),
            "--snapshot-json",
            str(snapshot_json),
        ],
        env=_build_env(),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    try:
        _wait_for_socket(diagd_proc, diagd_socket, timeout_s=8)
        _wait_for_socket(telemetry_proc, telemetry_socket, timeout_s=8)

        channel = grpc.insecure_channel(f"unix://{telemetry_socket}")
        try:
            stub = vehicle_pb2_grpc.TelemetryServiceStub(channel)
            stream = stub.StreamSnapshots(vehicle_pb2.Empty(), timeout=3.0)
            snapshot = None
            deadline = time.time() + 3.0
            while time.time() < deadline:
                candidate = next(stream)
                if candidate.engine_rpm.value > 0:
                    snapshot = candidate
                    break
        finally:
            channel.close()

        assert snapshot is not None
        assert snapshot.engine_rpm.value > 0
        assert snapshot.coolant_temp_c.value > 0
        assert snapshot.battery_voltage_v.value >= 9.0
        assert snapshot.fuel_level_pct.value >= 0.0
        assert int(vehicle_pb2.SOURCE_TYPE_ANALOG_FRONTEND) in list(snapshot.sources_active)
    finally:
        _terminate_process(telemetry_proc)
        _terminate_process(diagd_proc)
        with contextlib.suppress(FileNotFoundError):
            diagd_socket.unlink()
        with contextlib.suppress(FileNotFoundError):
            telemetry_socket.unlink()
