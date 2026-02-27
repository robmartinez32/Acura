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

if str(GEN_PY_DIR) not in sys.path:
    sys.path.insert(0, str(GEN_PY_DIR))

try:
    import grpc
    import vehicle_pb2
    import vehicle_pb2_grpc
except ImportError:  # pragma: no cover
    grpc = None


@pytest.mark.skipif(grpc is None, reason="grpc stubs/deps not installed")
def test_diagd_get_health_over_uds(tmp_path: Path) -> None:
    socket_path = Path("/tmp") / f"retrocar-diagd-{uuid.uuid4().hex[:8]}.sock"
    heartbeat_path = tmp_path / "diagd.heartbeat"
    snapshot_path = tmp_path / "health_snapshot.json"
    config_path = tmp_path / "diagd.json"
    config_path.write_text("{}", encoding="utf-8")

    diagd_script = ROOT_DIR / "services" / "diagd" / "main.py"

    env = os.environ.copy()
    existing_python_path = env.get("PYTHONPATH", "")
    base_python_path = f"{ROOT_DIR}:{COMMON_PY_DIR}:{GEN_PY_DIR}"
    env["PYTHONPATH"] = (
        f"{base_python_path}:{existing_python_path}"
        if existing_python_path
        else base_python_path
    )

    proc = subprocess.Popen(
        [
            sys.executable,
            str(diagd_script),
            "--config",
            str(config_path),
            "--heartbeat-path",
            str(heartbeat_path),
            "--grpc-socket",
            str(socket_path),
            "--health-snapshot",
            str(snapshot_path),
        ],
        env=env,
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
                raise AssertionError(f"diagd exited early\nstdout={stdout}\nstderr={stderr}")
            time.sleep(0.1)
        else:
            raise AssertionError("Timed out waiting for diagd UDS socket")

        channel = grpc.insecure_channel(f"unix://{socket_path}")
        stub = vehicle_pb2_grpc.HealthServiceStub(channel)
        response = stub.GetHealth(vehicle_pb2.Empty(), timeout=3)
        channel.close()

        assert response.service_name == "diagd"
        assert response.status == vehicle_pb2.HEALTH_STATUS_LEVEL_OK
        assert any("gRPC health endpoint" in detail for detail in response.details)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=3)
        with contextlib.suppress(FileNotFoundError):
            socket_path.unlink()
