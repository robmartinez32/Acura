from __future__ import annotations

import contextlib
import json
import os
import subprocess
import sys
import tarfile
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


def _read_bundle_json(bundle_path: Path, member_name: str) -> dict[str, object]:
    with tarfile.open(bundle_path, "r:gz") as archive:
        with archive.extractfile(member_name) as member:
            assert member is not None
            return json.loads(member.read().decode("utf-8"))


@pytest.mark.skipif(grpc is None, reason="grpc deps not installed")
def test_diagd_exports_redacted_bundle_on_request(tmp_path: Path) -> None:
    unique = uuid.uuid4().hex[:8]
    diagd_socket = Path("/tmp") / f"retrocar-diagd-{unique}.sock"
    health_snapshot = tmp_path / "health_snapshot.json"
    telemetry_snapshot = tmp_path / "telemetry_snapshot.json"
    storage_snapshot = tmp_path / "storage_snapshot.json"
    bundle_dir = tmp_path / "bundles"
    bundle_request = tmp_path / "bundle_request.json"
    bundle_result = tmp_path / "bundle_result.json"

    telemetry_snapshot.write_text(
        json.dumps({"lat": 36.114647, "lon": -115.172813, "speed_mps": 14.5}),
        encoding="utf-8",
    )
    storage_snapshot.write_text(
        json.dumps({"wifi_ssid": "shop-network", "api_token": "top-secret"}),
        encoding="utf-8",
    )

    diagd_config = tmp_path / "diagd.json"
    diagd_config.write_text(
        '{"snapshot_interval_s": 0.2, "bundle_poll_interval_s": 0.2}',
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
            str(storage_snapshot),
            "--bundle-dir",
            str(bundle_dir),
            "--bundle-request-json",
            str(bundle_request),
            "--bundle-result-json",
            str(bundle_result),
        ],
        env=_build_env(),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    try:
        _wait_for_socket(diagd_proc, diagd_socket, timeout_s=8)

        bundle_request.write_text(json.dumps({"reason": "integration-test"}), encoding="utf-8")

        deadline = time.time() + 12
        result_payload: dict[str, object] | None = None
        while time.time() < deadline:
            if bundle_result.exists():
                result_payload = json.loads(bundle_result.read_text(encoding="utf-8"))
                if bool(result_payload.get("ok", False)):
                    break
            time.sleep(0.2)

        assert result_payload is not None, "bundle result was never produced"
        assert result_payload.get("ok") is True
        bundle_path = Path(str(result_payload.get("bundle_path", "")))
        assert bundle_path.exists()

        telemetry_export = _read_bundle_json(bundle_path, "telemetry_snapshot.json")
        assert telemetry_export["lat"] == "[REDACTED]"
        assert telemetry_export["lon"] == "[REDACTED]"

        storage_export = _read_bundle_json(bundle_path, "storage_snapshot.json")
        assert storage_export["wifi_ssid"] == "[REDACTED]"
        assert storage_export["api_token"] == "[REDACTED]"
    finally:
        _terminate_process(diagd_proc)
        with contextlib.suppress(FileNotFoundError):
            diagd_socket.unlink()
