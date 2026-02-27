from __future__ import annotations

import contextlib
import json
import os
import select
import subprocess
import sys
import threading
import time
import tty
import uuid
from pathlib import Path

import pytest

from mcus.rgb_mcu.firmware import RGBMCUFirmware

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

try:
    import serial as _pyserial  # type: ignore[import-untyped]
except ImportError:  # pragma: no cover
    _pyserial = None


class PTYRGBBridge:
    def __init__(self, master_fd: int) -> None:
        self._master_fd = master_fd
        self._stop_event = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._firmware = RGBMCUFirmware()

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        self._thread.join(timeout=2.0)

    def _run(self) -> None:
        os.set_blocking(self._master_fd, False)
        while not self._stop_event.is_set():
            readable, _, _ = select.select([self._master_fd], [], [], 0.05)
            if not readable:
                continue
            try:
                payload = os.read(self._master_fd, 4096)
            except BlockingIOError:
                continue
            except OSError:
                return
            if not payload:
                continue
            response = self._firmware.process_bytes(payload)
            if response:
                with contextlib.suppress(OSError):
                    os.write(self._master_fd, response)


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
        return proc.communicate(timeout=3)
    except subprocess.TimeoutExpired:
        proc.kill()
        return proc.communicate(timeout=3)


def _read_health_details(lighting_socket: Path) -> dict[str, str]:
    channel = grpc.insecure_channel(f"unix://{lighting_socket}")
    try:
        stub = vehicle_pb2_grpc.HealthServiceStub(channel)
        response = stub.GetHealth(vehicle_pb2.Empty(), timeout=3.0)
    finally:
        channel.close()
    details: dict[str, str] = {}
    for item in response.details:
        text = str(item)
        if "=" not in text:
            continue
        key, value = text.split("=", 1)
        details[key] = value
    return details


def _set_mode(lighting_socket: Path, *, r: int, g: int, b: int) -> None:
    channel = grpc.insecure_channel(f"unix://{lighting_socket}")
    try:
        stub = vehicle_pb2_grpc.LightingServiceStub(channel)
        stub.SetMode(
            vehicle_pb2.LightingCommand(
                preset_id="serial-hil",
                r=r,
                g=g,
                b=b,
                brightness=0.35,
                mode=vehicle_pb2.LIGHTING_MODE_STATIC,
                allowed_while_driving=False,
            ),
            timeout=3.0,
        )
    finally:
        channel.close()


def _wait_for_condition(
    predicate: callable[[], bool],
    timeout_s: float,
) -> bool:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.1)
    return False


@pytest.mark.skipif(grpc is None or _pyserial is None, reason="grpc/pyserial unavailable")
def test_lightingd_serial_transport_reconnects_after_backoff(tmp_path: Path) -> None:
    unique = uuid.uuid4().hex[:8]
    diagd_socket = Path("/tmp") / f"retrocar-diagd-{unique}.sock"
    lighting_socket = Path("/tmp") / f"retrocar-lighting-{unique}.sock"

    telemetry_snapshot = tmp_path / "telemetry_snapshot.json"
    telemetry_snapshot.write_text(
        json.dumps({"vehicle_speed_mps": {"value": 0.0}}),
        encoding="utf-8",
    )

    master_fd, slave_fd = os.openpty()
    tty.setraw(master_fd)
    tty.setraw(slave_fd)
    slave_path = os.ttyname(slave_fd)

    diagd_config = tmp_path / "diagd.json"
    lighting_config = tmp_path / "lightingd.json"
    diagd_config.write_text("{}", encoding="utf-8")
    lighting_config.write_text(
        json.dumps(
            {
                "tick_interval_s": 0.1,
                "rgb_transport_backend": "serial",
                "rgb_serial_device": slave_path,
                "rgb_serial_baud_rate": 115200,
                "rgb_serial_read_timeout_s": 0.02,
                "rgb_serial_write_timeout_s": 0.2,
                "rgb_ack_timeout_s": 0.12,
                "rgb_reconnect_backoff_initial_s": 0.2,
                "rgb_reconnect_backoff_max_s": 0.4,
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

    bridge: PTYRGBBridge | None = None
    try:
        _wait_for_socket(diagd_proc, diagd_socket, timeout_s=8)
        _wait_for_socket(lighting_proc, lighting_socket, timeout_s=8)

        _set_mode(lighting_socket, r=10, g=20, b=30)

        first_failure_details: dict[str, str] = {}

        def _first_failed() -> bool:
            nonlocal first_failure_details
            details = _read_health_details(lighting_socket)
            if details.get("transport_last_command_ok", "True") == "False":
                first_failure_details = details
                return True
            return False

        assert _wait_for_condition(_first_failed, timeout_s=8), "serial failure state not observed"
        assert int(first_failure_details.get("transport_error_count", "0")) >= 1
        assert first_failure_details.get("transport_last_error", "none") != "none"

        bridge = PTYRGBBridge(master_fd)
        bridge.start()

        retry_ms = int(first_failure_details.get("transport_next_retry_ms", "0"))
        sleep_s = max(0.35, (retry_ms / 1000.0) + 0.2)
        time.sleep(sleep_s)

        _set_mode(lighting_socket, r=50, g=60, b=70)

        recovered_details: dict[str, str] = {}

        def _recovered() -> bool:
            nonlocal recovered_details
            details = _read_health_details(lighting_socket)
            if (
                details.get("transport_last_command_ok", "False") == "True"
                and details.get("transport_link_state", "") == "online"
                and int(details.get("transport_ack_count", "0")) >= 1
            ):
                recovered_details = details
                return True
            return False

        assert _wait_for_condition(_recovered, timeout_s=10), "serial recovery state not observed"
        assert int(recovered_details.get("transport_reconnect_count", "0")) >= 1
    finally:
        if bridge is not None:
            bridge.stop()
        lighting_stdout, lighting_stderr = _terminate_process(lighting_proc)
        diagd_stdout, diagd_stderr = _terminate_process(diagd_proc)

        artifact_dir = os.environ.get("RETROCAR_SERIAL_HIL_LOG_DIR")
        if artifact_dir:
            artifact_path = Path(artifact_dir)
            artifact_path.mkdir(parents=True, exist_ok=True)
            (artifact_path / "lightingd.stdout.log").write_text(lighting_stdout, encoding="utf-8")
            (artifact_path / "lightingd.stderr.log").write_text(lighting_stderr, encoding="utf-8")
            (artifact_path / "diagd.stdout.log").write_text(diagd_stdout, encoding="utf-8")
            (artifact_path / "diagd.stderr.log").write_text(diagd_stderr, encoding="utf-8")

        with contextlib.suppress(FileNotFoundError):
            diagd_socket.unlink()
        with contextlib.suppress(FileNotFoundError):
            lighting_socket.unlink()
        with contextlib.suppress(OSError):
            os.close(master_fd)
        with contextlib.suppress(OSError):
            os.close(slave_fd)
