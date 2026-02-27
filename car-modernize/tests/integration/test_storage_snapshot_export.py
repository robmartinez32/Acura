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
def test_storaged_exports_storage_snapshot_json(tmp_path: Path) -> None:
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

    diagd_config.write_text("{}", encoding="utf-8")
    telemetry_config.write_text(
        '{"tick_interval_s": 0.05, "stream_interval_s": 0.05, '
        '"simulated_gps_interval_s": 0.05, "simulated_imu_interval_s": 0.05}',
        encoding="utf-8",
    )
    storaged_config.write_text('{"storage_snapshot_interval_s": 0.5}', encoding="utf-8")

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
        payload: dict[str, object] | None = None
        while time.time() < deadline:
            if storage_snapshot_json.exists():
                raw = storage_snapshot_json.read_text(encoding="utf-8")
                payload = json.loads(raw)
                counts = payload.get("counts", {})
                if isinstance(counts, dict) and int(counts.get("telemetry_samples", 0)) > 0:
                    break
            time.sleep(0.2)

        assert payload is not None, "storage snapshot json was never produced"
        counts = payload.get("counts", {})
        assert isinstance(counts, dict)
        assert int(counts.get("telemetry_samples", 0)) > 0
        recent_alerts = payload.get("recent_alerts", [])
        recent_trips = payload.get("recent_trips", [])
        retention_policy = payload.get("retention_policy", {})
        schema_version = payload.get("schema_version", 0)
        assert isinstance(recent_alerts, list)
        assert isinstance(recent_trips, list)
        assert isinstance(retention_policy, dict)
        assert int(schema_version) >= 1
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
