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
def test_telemetryd_obd_scaffold_emits_obd_source_and_speed(tmp_path: Path) -> None:
    unique = uuid.uuid4().hex[:8]
    diagd_socket = Path("/tmp") / f"retrocar-diagd-{unique}.sock"
    telemetry_socket = Path("/tmp") / f"retrocar-telemetry-{unique}.sock"
    telemetry_config = tmp_path / "telemetryd-obd.json"
    diagd_config = tmp_path / "diagd-obd.json"

    diagd_config.write_text("{}", encoding="utf-8")
    telemetry_config.write_text(
        json.dumps(
            {
                "tick_interval_s": 0.05,
                "stream_interval_s": 0.05,
                "enable_simulated_sources": True,
                "enable_simulated_obd_source": True,
                "simulated_gps_interval_s": 0.05,
                "simulated_imu_interval_s": 0.05,
                "simulated_obd_interval_s": 0.05,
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
            str(tmp_path / "telemetry_snapshot.json"),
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
            health_stub = vehicle_pb2_grpc.HealthServiceStub(channel)
            stream = stub.StreamSnapshots(vehicle_pb2.Empty(), timeout=4.0)
            found_obd = False
            speed_value = 0.0
            deadline = time.time() + 4.0
            while time.time() < deadline:
                snapshot = next(stream)
                speed_value = float(snapshot.vehicle_speed_mps.value)
                if int(vehicle_pb2.SOURCE_TYPE_OBD) in list(snapshot.sources_active):
                    found_obd = True
                    break

            report = health_stub.GetHealth(vehicle_pb2.Empty(), timeout=2.0)
            details = list(report.details)
        finally:
            channel.close()

        assert found_obd is True
        assert speed_value > 0.0
        assert any("obd_link_state=" in item for item in details)
        assert any("obd_pid_speed_age_ms=" in item for item in details)
    finally:
        _terminate_process(telemetry_proc)
        _terminate_process(diagd_proc)
        with contextlib.suppress(FileNotFoundError):
            diagd_socket.unlink()
        with contextlib.suppress(FileNotFoundError):
            telemetry_socket.unlink()


@pytest.mark.skipif(grpc is None, reason="grpc stubs/deps not installed")
def test_telemetryd_alert_stream_emits_rule_alerts(tmp_path: Path) -> None:
    unique = uuid.uuid4().hex[:8]
    missing_diagd_socket = Path("/tmp") / f"retrocar-missing-diagd-{unique}.sock"
    telemetry_socket = Path("/tmp") / f"retrocar-telemetry-alert-{unique}.sock"
    telemetry_config = tmp_path / "telemetryd-alerts.json"

    telemetry_config.write_text(
        json.dumps(
            {
                "tick_interval_s": 0.05,
                "stream_interval_s": 0.05,
                "enable_simulated_sources": False,
                "enable_simulated_analog_frontend": True,
                "simulated_analog_interval_s": 0.05,
                "low_voltage_threshold_v": 15.0,
                "low_voltage_hold_ms": 0,
                "alert_cooldown_ms": 0,
            }
        ),
        encoding="utf-8",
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
            str(missing_diagd_socket),
            "--grpc-socket",
            str(telemetry_socket),
            "--snapshot-json",
            str(tmp_path / "telemetry_snapshot.json"),
        ],
        env=_build_env(),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    try:
        _wait_for_socket(telemetry_proc, telemetry_socket, timeout_s=8)
        channel = grpc.insecure_channel(f"unix://{telemetry_socket}")
        try:
            stub = vehicle_pb2_grpc.TelemetryServiceStub(channel)
            stream = stub.StreamAlerts(vehicle_pb2.Empty(), timeout=6.0)
            codes: set[str] = set()
            deadline = time.time() + 6.0
            while time.time() < deadline and len(codes) < 2:
                alert = next(stream)
                codes.add(str(alert.code))
        finally:
            channel.close()

        assert "LOW_VOLTAGE" in codes
        assert "DIAGD_UNREACHABLE" in codes
    finally:
        _terminate_process(telemetry_proc)
        with contextlib.suppress(FileNotFoundError):
            telemetry_socket.unlink()
