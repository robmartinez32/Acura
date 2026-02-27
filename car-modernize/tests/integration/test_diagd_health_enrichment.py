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
def test_diagd_enriches_health_snapshot_with_grpc_details(tmp_path: Path) -> None:
    socket_dir = Path("/tmp") / f"retrocar-diagd-enrich-{uuid.uuid4().hex[:8]}"
    socket_dir.mkdir(parents=True, exist_ok=True)
    diagd_socket = socket_dir / "diagd.grpc.sock"
    lighting_socket = socket_dir / "lightingd.grpc.sock"
    health_snapshot = tmp_path / "health_snapshot.json"
    telemetry_snapshot = tmp_path / "telemetry_snapshot.json"
    telemetry_snapshot.write_text(
        json.dumps({"vehicle_speed_mps": {"value": 0.0}}),
        encoding="utf-8",
    )

    diagd_config = tmp_path / "diagd.json"
    lighting_config = tmp_path / "lightingd.json"
    diagd_config.write_text(
        json.dumps(
            {
                "snapshot_interval_s": 0.2,
                "stale_after_ms": 2000,
                "grpc_probe_enabled": True,
                "grpc_probe_timeout_s": 0.3,
                "service_socket_dir": str(socket_dir),
            }
        ),
        encoding="utf-8",
    )
    lighting_config.write_text(
        json.dumps(
            {
                "tick_interval_s": 0.2,
                "rgb_transport_backend": "loopback",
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
            str(health_snapshot),
            "--telemetry-snapshot",
            str(telemetry_snapshot),
            "--storage-snapshot",
            str(tmp_path / "storage_snapshot.json"),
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
            stub = vehicle_pb2_grpc.LightingServiceStub(channel)
            stub.SetMode(
                vehicle_pb2.LightingCommand(
                    preset_id="diagd-enrich",
                    r=20,
                    g=30,
                    b=40,
                    brightness=0.3,
                    mode=vehicle_pb2.LIGHTING_MODE_STATIC,
                    allowed_while_driving=False,
                ),
                timeout=3.0,
            )
        finally:
            channel.close()

        deadline = time.time() + 8
        snapshot_payload: dict[str, object] | None = None
        while time.time() < deadline:
            if health_snapshot.exists():
                candidate = json.loads(health_snapshot.read_text(encoding="utf-8"))
                services = candidate.get("services", [])
                if isinstance(services, list):
                    for entry in services:
                        if (
                            isinstance(entry, dict)
                            and entry.get("service_name") == "lightingd"
                            and isinstance(entry.get("details"), list)
                            and any(
                                str(detail).startswith("transport_backend=")
                                for detail in entry.get("details", [])
                            )
                        ):
                            snapshot_payload = candidate
                            break
            if snapshot_payload is not None:
                break
            time.sleep(0.2)

        assert snapshot_payload is not None, "enriched health snapshot was not produced"
        services = {
            str(entry["service_name"]): entry
            for entry in snapshot_payload.get("services", [])
            if isinstance(entry, dict) and "service_name" in entry
        }
        lighting = services["lightingd"]
        details = [str(item) for item in lighting.get("details", [])]
        assert "transport_backend=loopback" in details
        assert any(item.startswith("transport_ack_count=") for item in details)
    finally:
        _terminate_process(lighting_proc)
        _terminate_process(diagd_proc)
        with contextlib.suppress(FileNotFoundError):
            diagd_socket.unlink()
        with contextlib.suppress(FileNotFoundError):
            lighting_socket.unlink()
        with contextlib.suppress(OSError):
            socket_dir.rmdir()
