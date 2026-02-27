from __future__ import annotations

import contextlib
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
SERVICE_NAMES = ["telemetryd", "storaged", "lightingd", "headlightd", "voiced"]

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


@pytest.mark.skipif(grpc is None, reason="grpc stubs/deps not installed")
@pytest.mark.parametrize("service_name", SERVICE_NAMES)
def test_non_diagd_service_exposes_health_uds(service_name: str, tmp_path: Path) -> None:
    socket_path = Path("/tmp") / f"retrocar-{service_name}-{uuid.uuid4().hex[:8]}.sock"
    heartbeat_path = tmp_path / f"{service_name}.heartbeat"
    config_path = tmp_path / f"{service_name}.json"
    missing_diagd_socket = tmp_path / "missing-diagd.sock"
    missing_telemetry_socket = tmp_path / "missing-telemetry.sock"
    telemetry_snapshot_json = tmp_path / "telemetry_snapshot.json"
    storage_snapshot_json = tmp_path / "storage_snapshot.json"
    db_path = tmp_path / f"{service_name}.db"
    config_path.write_text('{"tick_interval_s": 0.2}', encoding="utf-8")

    service_script = ROOT_DIR / "services" / service_name / "main.py"

    cmd = [
        sys.executable,
        str(service_script),
        "--config",
        str(config_path),
        "--heartbeat-path",
        str(heartbeat_path),
        "--grpc-socket",
        str(socket_path),
        "--health-socket",
        str(missing_diagd_socket),
    ]
    if service_name == "storaged":
        cmd.extend(
            [
                "--telemetry-socket",
                str(missing_telemetry_socket),
                "--db-path",
                str(db_path),
                "--storage-snapshot-json",
                str(storage_snapshot_json),
            ]
        )
    elif service_name == "telemetryd":
        cmd.extend(
            [
                "--snapshot-json",
                str(telemetry_snapshot_json),
            ]
        )

    proc = subprocess.Popen(
        cmd,
        env=_build_env(),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    try:
        deadline = time.time() + 8
        while time.time() < deadline:
            if socket_path.exists():
                break
            if proc.poll() is not None:
                stdout, stderr = proc.communicate(timeout=2)
                raise AssertionError(
                    f"{service_name} exited early\nstdout={stdout}\nstderr={stderr}"
                )
            time.sleep(0.1)
        else:
            raise AssertionError(f"Timed out waiting for {service_name} UDS socket")

        channel = grpc.insecure_channel(f"unix://{socket_path}")
        stub = vehicle_pb2_grpc.HealthServiceStub(channel)
        response = stub.GetHealth(vehicle_pb2.Empty(), timeout=3)
        channel.close()

        assert response.service_name == service_name
        assert response.status == vehicle_pb2.HEALTH_STATUS_LEVEL_OK
        assert any("online" in detail for detail in response.details)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=3)
        with contextlib.suppress(FileNotFoundError):
            socket_path.unlink()
