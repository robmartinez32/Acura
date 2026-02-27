from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Mapping
from typing import Any, Protocol, cast

from common_py.rgb_protocol import (
    ACK_STATUS_OK,
    MSG_ACK,
    MSG_SET_MODE,
    RGBFrameDecoder,
    build_set_mode_payload,
    encode_frame,
    parse_ack_payload,
)

from mcus.rgb_mcu.firmware import RGBMCUFirmware

try:
    import serial  # type: ignore[import-untyped]

    HAS_PYSERIAL = True
except ImportError:  # pragma: no cover - optional dependency
    HAS_PYSERIAL = False
    serial = None


class _SerialPortLike(Protocol):
    def write(self, data: bytes) -> int: ...

    def read(self, size: int = 1) -> bytes: ...

    def close(self) -> None: ...

    @property
    def is_open(self) -> bool: ...  # pragma: no cover - protocol only


def _normalize_backend(raw: str) -> str:
    value = raw.strip().lower()
    if value in {"serial", "loopback", "disabled"}:
        return value
    return "disabled"


def _brightness_to_u8(brightness: float) -> int:
    return max(0, min(255, int(round(brightness * 255.0))))


class RGBTransportClient:
    def __init__(self, config: Mapping[str, Any], logger: logging.Logger) -> None:
        self._logger = logger
        self._backend = _normalize_backend(str(config.get("rgb_transport_backend", "disabled")))
        self._serial_device = str(config.get("rgb_serial_device", "/dev/ttyACM0"))
        self._serial_baud_rate = int(config.get("rgb_serial_baud_rate", 115200))
        self._serial_read_timeout_s = float(config.get("rgb_serial_read_timeout_s", 0.05))
        self._serial_write_timeout_s = float(config.get("rgb_serial_write_timeout_s", 0.2))
        self._ack_timeout_s = float(config.get("rgb_ack_timeout_s", 0.35))
        self._reconnect_backoff_initial_s = float(
            config.get("rgb_reconnect_backoff_initial_s", 0.5)
        )
        self._reconnect_backoff_max_s = float(config.get("rgb_reconnect_backoff_max_s", 8.0))

        self._loopback_firmware = RGBMCUFirmware(
            watchdog_timeout_s=float(config.get("rgb_watchdog_timeout_s", 2.0)),
            safe_mode=int(config.get("rgb_safe_mode", 1)),
            safe_brightness=int(config.get("rgb_safe_brightness_u8", 32)),
            safe_r=int(config.get("rgb_safe_r", 8)),
            safe_g=int(config.get("rgb_safe_g", 8)),
            safe_b=int(config.get("rgb_safe_b", 8)),
        )

        self._lock = asyncio.Lock()
        self._seq = 0
        self._serial_handle: _SerialPortLike | None = None
        self._next_retry_monotonic = 0.0
        self._current_backoff_s = self._reconnect_backoff_initial_s

        if self._backend == "disabled":
            self._transport_link_state = "disabled"
        elif self._backend == "loopback":
            self._transport_link_state = "online"
        else:
            self._transport_link_state = "disconnected"
        self._tx_count = 0
        self._ack_count = 0
        self._error_count = 0
        self._reconnect_count = 0
        self._last_error = "none"
        self._last_rtt_ms = 0.0
        self._last_ack_status_code = -1
        self._last_ack_fault_flags = 0
        self._watchdog_fallback_count = 0

    def close(self) -> None:
        self._close_serial()

    def status_snapshot(self) -> dict[str, Any]:
        now_ms = int(time.time() * 1000)
        next_retry_ms = 0
        if self._next_retry_monotonic > 0:
            delta_s = max(0.0, self._next_retry_monotonic - time.monotonic())
            next_retry_ms = int(delta_s * 1000.0)

        snapshot = {
            "transport_backend": self._backend,
            "transport_link_state": self._transport_link_state,
            "transport_tx_count": self._tx_count,
            "transport_ack_count": self._ack_count,
            "transport_error_count": self._error_count,
            "transport_reconnect_count": self._reconnect_count,
            "transport_last_error": self._last_error,
            "transport_last_rtt_ms": round(self._last_rtt_ms, 3),
            "transport_last_ack_status_code": self._last_ack_status_code,
            "transport_last_ack_fault_flags": self._last_ack_fault_flags,
            "transport_next_retry_ms": next_retry_ms,
            "transport_watchdog_fallback_count": self._watchdog_fallback_count,
            "transport_snapshot_ts_ms": now_ms,
        }
        if self._backend == "loopback":
            mcu = self._loopback_firmware.snapshot()
            snapshot["mcu_watchdog_fallback_active"] = bool(mcu["watchdog_fallback_active"])
            snapshot["mcu_mode"] = int(mcu["mode"])
            snapshot["mcu_brightness"] = int(mcu["brightness"])
            snapshot["mcu_decoder_dropped_bytes"] = int(mcu["decoder_dropped_bytes"])
            snapshot["mcu_decoder_decode_errors"] = int(mcu["decoder_decode_errors"])
        return snapshot

    def tick(self) -> bool:
        if self._backend != "loopback":
            return False
        fallback_applied = self._loopback_firmware.tick()
        if fallback_applied:
            self._watchdog_fallback_count += 1
            self._logger.warning("rgb loopback watchdog fallback applied")
        return fallback_applied

    async def apply_command(
        self,
        *,
        mode: int,
        brightness: float,
        r: int,
        g: int,
        b: int,
        allow_while_driving: bool,
        unsafe_mode_enabled: bool,
    ) -> dict[str, Any]:
        async with self._lock:
            self._tx_count += 1
            self._seq = (self._seq + 1) & 0xFFFF
            seq = self._seq
            payload = build_set_mode_payload(
                mode=mode,
                brightness=_brightness_to_u8(brightness),
                r=r,
                g=g,
                b=b,
                allow_while_driving=allow_while_driving,
                unsafe_mode_enabled=unsafe_mode_enabled,
            )
            frame = encode_frame(MSG_SET_MODE, seq, payload)
            started = time.monotonic()
            try:
                if self._backend == "disabled":
                    self._transport_link_state = "disabled"
                    return {
                        "ok": True,
                        "transport_skipped": True,
                        "reason": "transport_disabled",
                    }
                if self._backend == "loopback":
                    ack = self._exchange_loopback(frame, seq)
                elif self._backend == "serial":
                    ack = await asyncio.to_thread(self._exchange_serial, frame, seq)
                else:
                    raise RuntimeError(f"unsupported transport backend:{self._backend}")
            except Exception as exc:
                self._error_count += 1
                self._last_error = str(exc)
                if self._backend == "serial":
                    self._transport_link_state = "disconnected"
                    self._close_serial()
                    self._schedule_retry()
                return {
                    "ok": False,
                    "error": self._last_error,
                }

            self._ack_count += 1
            self._last_rtt_ms = (time.monotonic() - started) * 1000.0
            self._last_ack_status_code = int(ack.status_code)
            self._last_ack_fault_flags = int(ack.fault_flags)
            self._last_error = "none"
            self._transport_link_state = "online"
            return {
                "ok": int(ack.status_code) == ACK_STATUS_OK,
                "ack_status_code": int(ack.status_code),
                "ack_fault_flags": int(ack.fault_flags),
                "ack_mode": int(ack.mode),
                "ack_brightness_u8": int(ack.brightness),
            }

    def _exchange_loopback(self, frame: bytes, seq: int) -> Any:
        response_bytes = self._loopback_firmware.process_bytes(frame)
        decoder = RGBFrameDecoder()
        for response in decoder.feed(response_bytes):
            if response.msg_type != MSG_ACK or response.seq != seq:
                continue
            return parse_ack_payload(response.payload)
        raise TimeoutError("loopback_ack_timeout")

    def _exchange_serial(self, frame: bytes, seq: int) -> Any:
        port = self._ensure_serial_connected()
        if port is None:
            raise RuntimeError("serial_transport_unavailable")

        write_count = port.write(frame)
        if write_count != len(frame):
            raise RuntimeError("short_serial_write")

        decoder = RGBFrameDecoder()
        deadline = time.monotonic() + self._ack_timeout_s
        while time.monotonic() < deadline:
            chunk = port.read(256)
            if not chunk:
                continue
            for response in decoder.feed(chunk):
                if response.msg_type != MSG_ACK or response.seq != seq:
                    continue
                return parse_ack_payload(response.payload)

        raise TimeoutError("serial_ack_timeout")

    def _ensure_serial_connected(self) -> _SerialPortLike | None:
        if self._serial_handle is not None and bool(getattr(self._serial_handle, "is_open", True)):
            return self._serial_handle

        now = time.monotonic()
        if now < self._next_retry_monotonic:
            self._transport_link_state = "backoff"
            return None

        if not HAS_PYSERIAL or serial is None:
            self._register_connect_error("pyserial_not_installed")
            return None

        try:
            handle = cast(
                _SerialPortLike,
                serial.Serial(
                    self._serial_device,
                    baudrate=self._serial_baud_rate,
                    timeout=self._serial_read_timeout_s,
                    write_timeout=self._serial_write_timeout_s,
                ),
            )
        except Exception as exc:  # pragma: no cover - hardware dependent
            self._register_connect_error(f"serial_connect_failed:{exc}")
            return None

        self._serial_handle = handle
        self._transport_link_state = "online"
        self._reconnect_count += 1
        self._next_retry_monotonic = 0.0
        self._current_backoff_s = self._reconnect_backoff_initial_s
        self._last_error = "none"
        return handle

    def _register_connect_error(self, error: str) -> None:
        self._error_count += 1
        self._last_error = error
        self._schedule_retry()

    def _schedule_retry(self) -> None:
        self._transport_link_state = "disconnected"
        self._next_retry_monotonic = time.monotonic() + self._current_backoff_s
        self._current_backoff_s = min(
            self._current_backoff_s * 2.0,
            self._reconnect_backoff_max_s,
        )

    def _close_serial(self) -> None:
        if self._serial_handle is None:
            return
        try:
            self._serial_handle.close()
        except Exception:  # pragma: no cover - defensive cleanup
            pass
        finally:
            self._serial_handle = None
