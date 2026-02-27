from __future__ import annotations

import contextlib
import os
import sqlite3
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
    import vehicle_pb2
    import vehicle_pb2_grpc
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
def test_storaged_ingests_telemetry_stream(tmp_path: Path) -> None:
    unique = uuid.uuid4().hex[:8]
    diagd_socket = Path("/tmp") / f"retrocar-diagd-{unique}.sock"
    telemetry_socket = Path("/tmp") / f"retrocar-telemetry-{unique}.sock"
    storaged_socket = Path("/tmp") / f"retrocar-storaged-{unique}.sock"
    db_path = tmp_path / "telemetry.db"
    telemetry_snapshot_json = tmp_path / "telemetry_snapshot.json"
    storage_snapshot_json = tmp_path / "storage_snapshot.json"

    diagd_config = tmp_path / "diagd.json"
    telemetry_config = tmp_path / "telemetryd.json"
    storaged_config = tmp_path / "storaged.json"

    diagd_config.write_text('{"snapshot_interval_s": 0.2}', encoding="utf-8")
    telemetry_config.write_text(
        '{"tick_interval_s": 0.05, "stream_interval_s": 0.05, '
        '"simulated_gps_interval_s": 0.05, "simulated_imu_interval_s": 0.05}',
        encoding="utf-8",
    )
    storaged_config.write_text(
        '{"tick_interval_s": 0.2, "ingest_batch_size": 5, '
        '"ingest_flush_interval_s": 0.2, "stream_reconnect_delay_s": 0.2}',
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
            str(telemetry_snapshot_json),
        ],
        env=_build_env(),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    storaged_proc = subprocess.Popen(
        [
            sys.executable,
            str(ROOT_DIR / "services" / "storaged" / "main.py"),
            "--config",
            str(storaged_config),
            "--heartbeat-path",
            str(tmp_path / "storaged.heartbeat"),
            "--health-socket",
            str(diagd_socket),
            "--telemetry-socket",
            str(telemetry_socket),
            "--grpc-socket",
            str(storaged_socket),
            "--db-path",
            str(db_path),
            "--storage-snapshot-json",
            str(storage_snapshot_json),
        ],
        env=_build_env(),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    try:
        _wait_for_socket(diagd_proc, diagd_socket, timeout_s=8)
        _wait_for_socket(telemetry_proc, telemetry_socket, timeout_s=8)
        _wait_for_socket(storaged_proc, storaged_socket, timeout_s=8)

        deadline = time.time() + 12
        row_count = 0
        while time.time() < deadline:
            if db_path.exists():
                with sqlite3.connect(db_path) as conn:
                    cursor = conn.execute("SELECT COUNT(*) FROM telemetry_samples")
                    row_count = int(cursor.fetchone()[0])
                    if row_count > 0:
                        break
            time.sleep(0.2)

        assert row_count > 0, "storaged did not persist telemetry rows"

        channel = grpc.insecure_channel(f"unix://{storaged_socket}")
        stub = vehicle_pb2_grpc.HealthServiceStub(channel)
        response = stub.GetHealth(vehicle_pb2.Empty(), timeout=3)
        channel.close()

        assert response.service_name == "storaged"
        assert any("rows_written=" in detail for detail in response.details)
    finally:
        _terminate_process(storaged_proc)
        _terminate_process(telemetry_proc)
        _terminate_process(diagd_proc)
        with contextlib.suppress(FileNotFoundError):
            diagd_socket.unlink()
        with contextlib.suppress(FileNotFoundError):
            telemetry_socket.unlink()
        with contextlib.suppress(FileNotFoundError):
            storaged_socket.unlink()
