from __future__ import annotations

import asyncio
import importlib
import logging
import math
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .base import SensorFrame

serial: Any | None
try:  # pragma: no cover - optional dependency
    serial = importlib.import_module("serial")
except ImportError:  # pragma: no cover - optional dependency
    serial = None


class ObdTransportError(RuntimeError):
    pass


class ObdProtocolError(RuntimeError):
    pass


class ObdNoDataError(RuntimeError):
    pass


PidDecoder = Callable[[list[int]], float]


@dataclass(frozen=True)
class PidDefinition:
    field: str
    command: str
    response_pid: str
    min_payload_len: int
    base_confidence: float
    decoder: PidDecoder
    optional: bool = False


def _decode_speed_mps(payload: list[int]) -> float:
    kmh = float(payload[0])
    return kmh / 3.6


def _decode_rpm(payload: list[int]) -> float:
    value = (int(payload[0]) << 8) | int(payload[1])
    return float(value) / 4.0


def _decode_coolant(payload: list[int]) -> float:
    return float(payload[0]) - 40.0


def _decode_voltage(payload: list[int]) -> float:
    value = (int(payload[0]) << 8) | int(payload[1])
    return float(value) / 1000.0


PID_DEFINITIONS: tuple[PidDefinition, ...] = (
    PidDefinition(
        field="vehicle_speed_mps",
        command="010D",
        response_pid="0D",
        min_payload_len=1,
        base_confidence=0.94,
        decoder=_decode_speed_mps,
    ),
    PidDefinition(
        field="engine_rpm",
        command="010C",
        response_pid="0C",
        min_payload_len=2,
        base_confidence=0.95,
        decoder=_decode_rpm,
    ),
    PidDefinition(
        field="coolant_temp_c",
        command="0105",
        response_pid="05",
        min_payload_len=1,
        base_confidence=0.9,
        decoder=_decode_coolant,
    ),
    PidDefinition(
        field="battery_voltage_v",
        command="0142",
        response_pid="42",
        min_payload_len=2,
        base_confidence=0.84,
        decoder=_decode_voltage,
        optional=True,
    ),
)


def _normalize_response_lines(raw: str) -> list[str]:
    normalized = raw.replace("\r", "\n").replace(">", "\n")
    lines: list[str] = []
    for line in normalized.splitlines():
        text = line.strip().upper()
        if text:
            lines.append(text)
    return lines


def _tokenize_hex_line(line: str) -> list[str]:
    text = line.strip().upper()
    if not text:
        return []

    if " " in text:
        parts = [part for part in text.split() if part]
    else:
        if len(text) % 2 != 0:
            return []
        parts = [text[index : index + 2] for index in range(0, len(text), 2)]

    tokens: list[str] = []
    for part in parts:
        if len(part) != 2:
            continue
        if all(char in "0123456789ABCDEF" for char in part):
            tokens.append(part)
    return tokens


def _extract_pid_payload(lines: list[str], response_pid: str) -> list[int] | None:
    has_no_data = False
    for line in lines:
        if "NO DATA" in line:
            has_no_data = True
            continue
        if line in {"SEARCHING...", "STOPPED"} or line.startswith("BUS INIT"):
            continue

        tokens = _tokenize_hex_line(line)
        if len(tokens) < 2:
            continue
        for index in range(0, len(tokens) - 1):
            if tokens[index] != "41" or tokens[index + 1] != response_pid:
                continue
            payload_tokens = tokens[index + 2 :]
            payload: list[int] = []
            for token in payload_tokens:
                payload.append(int(token, 16))
            return payload

    if has_no_data:
        return None
    raise ObdProtocolError(f"missing or invalid response payload for PID {response_pid}")


class SimulatedObdSource:
    name = "simulated_obd"

    def __init__(self, interval_s: float = 0.1) -> None:
        self._interval_s = interval_s
        self._running = False
        self._tick = 0
        self._last_poll_latency_ms = 0.0
        self._last_pid = "none"
        self._last_frame_ts_ms = 0

    async def probe(self) -> bool:
        return True

    async def start(self) -> None:
        self._running = True

    async def stop(self) -> None:
        self._running = False

    async def read(self) -> SensorFrame:
        if not self._running:
            raise RuntimeError("simulated_obd source is not started")

        poll_start = time.monotonic()
        await asyncio.sleep(self._interval_s)
        self._tick += 1

        speed_mps = max(0.0, 16.0 + 6.0 * math.sin(self._tick / 9))
        rpm = max(700.0, 1800.0 + 900.0 * math.sin(self._tick / 6))
        coolant_c = 85.0 + 5.0 * math.sin(self._tick / 17)
        battery_v = 13.7 + 0.15 * math.sin(self._tick / 19)
        now_ms = int(time.time() * 1000)
        self._last_poll_latency_ms = max(0.0, (time.monotonic() - poll_start) * 1000.0)
        self._last_pid = PID_DEFINITIONS[self._tick % len(PID_DEFINITIONS)].field
        self._last_frame_ts_ms = now_ms

        return SensorFrame(
            source=self.name,
            timestamp_ms=now_ms,
            values={
                "vehicle_speed_mps": speed_mps,
                "engine_rpm": rpm,
                "coolant_temp_c": coolant_c,
                "battery_voltage_v": battery_v,
            },
            confidence={
                "vehicle_speed_mps": 0.94,
                "engine_rpm": 0.95,
                "coolant_temp_c": 0.9,
                "battery_voltage_v": 0.86,
            },
        )

    async def health(self) -> str:
        return "ok" if self._running else "stopped"

    def diagnostics(self) -> dict[str, Any]:
        now_ms = int(time.time() * 1000)
        age_ms = -1
        if self._last_frame_ts_ms > 0 and now_ms >= self._last_frame_ts_ms:
            age_ms = now_ms - self._last_frame_ts_ms
        return {
            "backend": "simulated",
            "link_state": "connected" if self._running else "stopped",
            "connected": self._running,
            "last_error": "none",
            "reconnect_attempts": 0,
            "current_backoff_s": 0.0,
            "next_retry_ms": 0,
            "last_poll_latency_ms": round(self._last_poll_latency_ms, 2),
            "pid_speed_age_ms": age_ms,
            "pid_rpm_age_ms": age_ms,
            "pid_coolant_age_ms": age_ms,
            "pid_battery_age_ms": age_ms,
            "pid_success_count": self._tick if self._running else 0,
            "pid_failure_count": 0,
            "last_pid": self._last_pid,
        }


class Elm327ObdSource:
    name = "elm327_obd"

    def __init__(
        self,
        *,
        device: Path,
        baud_rate: int = 38400,
        interval_s: float = 0.1,
        command_timeout_s: float = 0.25,
        reconnect_backoff_initial_s: float = 0.5,
        reconnect_backoff_max_s: float = 8.0,
        max_value_age_ms: int = 3000,
        logger: logging.Logger | None = None,
    ) -> None:
        self._device = device
        self._baud_rate = baud_rate
        self._interval_s = max(0.01, interval_s)
        self._command_timeout_s = max(0.05, command_timeout_s)
        self._reconnect_backoff_initial_s = max(0.1, reconnect_backoff_initial_s)
        self._reconnect_backoff_max_s = max(
            self._reconnect_backoff_initial_s,
            reconnect_backoff_max_s,
        )
        self._max_value_age_ms = max(200, max_value_age_ms)
        self._logger = logger or logging.getLogger("telemetryd.obd")

        self._dependency_available = serial is not None
        self._running = False
        self._connected = False
        self._serial_handle: Any | None = None
        self._next_read_monotonic = 0.0
        self._next_retry_monotonic = 0.0
        self._current_backoff_s = self._reconnect_backoff_initial_s

        self._pid_index = 0
        self._pid_cache_values: dict[str, float] = {}
        self._pid_cache_ts_ms: dict[str, int] = {}

        self._last_error = "none"
        self._last_poll_latency_ms = 0.0
        self._pid_success_count = 0
        self._pid_failure_count = 0
        self._reconnect_attempts = 0
        self._last_pid = "none"

    async def probe(self) -> bool:
        return self._dependency_available

    async def start(self) -> None:
        self._running = True
        self._next_read_monotonic = 0.0

    async def stop(self) -> None:
        self._running = False
        self._disconnect()

    async def read(self) -> SensorFrame:
        if not self._running:
            raise RuntimeError("elm327_obd source is not started")

        await self._wait_for_read_slot()
        request_ts_ms = int(time.time() * 1000)

        if not self._dependency_available:
            self._last_error = "pyserial_not_installed"
            return self._frame_from_cache(request_ts_ms)

        if not self._connected:
            if time.monotonic() < self._next_retry_monotonic:
                return self._frame_from_cache(request_ts_ms)
            try:
                await self._connect()
            except ObdTransportError as exc:
                self._schedule_reconnect(f"connect:{exc}")
                return self._frame_from_cache(request_ts_ms)

        pid = PID_DEFINITIONS[self._pid_index % len(PID_DEFINITIONS)]
        self._pid_index += 1
        self._last_pid = pid.field

        poll_start = time.monotonic()
        try:
            value = await self._query_pid(pid)
            if value is not None:
                sample_ts_ms = int(time.time() * 1000)
                self._pid_cache_values[pid.field] = value
                self._pid_cache_ts_ms[pid.field] = sample_ts_ms
            self._pid_success_count += 1
            self._last_error = "none"
        except ObdNoDataError:
            if not pid.optional:
                self._pid_failure_count += 1
                self._last_error = f"no_data:{pid.field}"
        except ObdProtocolError as exc:
            self._pid_failure_count += 1
            self._last_error = f"protocol:{exc}"
        except ObdTransportError as exc:
            self._pid_failure_count += 1
            self._schedule_reconnect(f"transport:{exc}")
        finally:
            self._last_poll_latency_ms = max(0.0, (time.monotonic() - poll_start) * 1000.0)

        return self._frame_from_cache(int(time.time() * 1000))

    async def health(self) -> str:
        if not self._dependency_available:
            return "missing_pyserial"
        if not self._running:
            return "stopped"
        if not self._connected:
            if time.monotonic() < self._next_retry_monotonic:
                return "reconnecting"
            return "disconnected"
        if self._freshness_age_ms(int(time.time() * 1000)) > self._max_value_age_ms:
            return "stale"
        return "ok"

    def diagnostics(self) -> dict[str, Any]:
        now_ms = int(time.time() * 1000)
        return {
            "backend": "elm327_serial",
            "link_state": self._link_state(now_ms),
            "connected": self._connected,
            "last_error": self._last_error,
            "reconnect_attempts": self._reconnect_attempts,
            "current_backoff_s": round(self._current_backoff_s, 3),
            "next_retry_ms": max(
                0,
                int((self._next_retry_monotonic - time.monotonic()) * 1000),
            ),
            "last_poll_latency_ms": round(self._last_poll_latency_ms, 2),
            "pid_speed_age_ms": self._pid_age_ms("vehicle_speed_mps", now_ms),
            "pid_rpm_age_ms": self._pid_age_ms("engine_rpm", now_ms),
            "pid_coolant_age_ms": self._pid_age_ms("coolant_temp_c", now_ms),
            "pid_battery_age_ms": self._pid_age_ms("battery_voltage_v", now_ms),
            "pid_success_count": self._pid_success_count,
            "pid_failure_count": self._pid_failure_count,
            "last_pid": self._last_pid,
        }

    async def _wait_for_read_slot(self) -> None:
        now = time.monotonic()
        if self._next_read_monotonic > now:
            await asyncio.sleep(self._next_read_monotonic - now)
        self._next_read_monotonic = time.monotonic() + self._interval_s

    async def _connect(self) -> None:
        if serial is None:
            raise ObdTransportError("pyserial_not_installed")

        handle = await asyncio.to_thread(self._open_serial_blocking)
        self._serial_handle = handle
        try:
            for command in ("ATZ", "ATE0", "ATL0", "ATS0", "ATH0", "ATSP0"):
                await self._send_command(command)
        except Exception as exc:
            self._disconnect()
            raise ObdTransportError(f"adapter_init_failed:{exc}") from exc

        self._connected = True
        self._last_error = "none"
        self._current_backoff_s = self._reconnect_backoff_initial_s
        self._next_retry_monotonic = 0.0

    def _open_serial_blocking(self) -> Any:
        if serial is None:
            raise ObdTransportError("pyserial_not_installed")
        try:
            return serial.Serial(
                str(self._device),
                baudrate=self._baud_rate,
                timeout=self._command_timeout_s,
                write_timeout=self._command_timeout_s,
            )
        except Exception as exc:  # pragma: no cover - depends on runtime serial layer
            raise ObdTransportError(str(exc)) from exc

    def _disconnect(self) -> None:
        handle = self._serial_handle
        self._serial_handle = None
        self._connected = False
        if handle is None:
            return
        try:
            handle.close()
        except Exception:
            return

    def _schedule_reconnect(self, error: str) -> None:
        self._disconnect()
        self._last_error = error
        self._reconnect_attempts += 1
        self._next_retry_monotonic = time.monotonic() + self._current_backoff_s
        self._current_backoff_s = min(
            self._reconnect_backoff_max_s,
            self._current_backoff_s * 2.0,
        )
        self._logger.warning(
            "obd reconnect scheduled",
            extra={
                "service": "telemetryd",
                "obd_error": error,
                "retry_in_s": round(
                    max(0.0, self._next_retry_monotonic - time.monotonic()),
                    3,
                ),
            },
        )

    async def _send_command(self, command: str) -> str:
        return await asyncio.to_thread(self._send_command_blocking, command)

    def _send_command_blocking(self, command: str) -> str:
        handle = self._serial_handle
        if handle is None:
            raise ObdTransportError("serial_disconnected")

        command_payload = f"{command}\r".encode("ascii")
        try:
            handle.reset_input_buffer()
        except Exception:
            pass

        try:
            handle.write(command_payload)
            handle.flush()
        except Exception as exc:
            raise ObdTransportError(f"write_failed:{exc}") from exc

        deadline = time.monotonic() + self._command_timeout_s
        chunks: list[bytes] = []
        while time.monotonic() < deadline:
            try:
                chunk = handle.read_until(b">")
            except Exception as exc:
                raise ObdTransportError(f"read_failed:{exc}") from exc
            if not chunk:
                break
            chunks.append(chunk)
            if b">" in chunk:
                break

        raw = b"".join(chunks).decode("ascii", errors="ignore")
        if not raw.strip():
            raise ObdTransportError(f"timeout:{command}")
        return raw

    async def _query_pid(self, pid: PidDefinition) -> float | None:
        response = await self._send_command(pid.command)
        lines = _normalize_response_lines(response)
        payload = _extract_pid_payload(lines, pid.response_pid)
        if payload is None:
            raise ObdNoDataError(pid.field)
        if len(payload) < pid.min_payload_len:
            raise ObdProtocolError(f"pid={pid.field} payload_too_short")
        try:
            return float(pid.decoder(payload))
        except Exception as exc:
            raise ObdProtocolError(f"pid={pid.field} decode_failed") from exc

    def _frame_from_cache(self, now_ms: int) -> SensorFrame:
        values: dict[str, float] = {}
        confidence: dict[str, float] = {}
        for pid in PID_DEFINITIONS:
            ts_ms = self._pid_cache_ts_ms.get(pid.field)
            if ts_ms is None or ts_ms <= 0 or now_ms < ts_ms:
                continue
            age_ms = now_ms - ts_ms
            if age_ms > self._max_value_age_ms:
                continue
            freshness = max(0.25, 1.0 - (age_ms / float(self._max_value_age_ms)))
            values[pid.field] = self._pid_cache_values[pid.field]
            confidence[pid.field] = max(0.1, min(1.0, pid.base_confidence * freshness))
        return SensorFrame(
            source=self.name,
            timestamp_ms=now_ms,
            values=values,
            confidence=confidence,
        )

    def _pid_age_ms(self, field: str, now_ms: int) -> int:
        ts_ms = self._pid_cache_ts_ms.get(field)
        if ts_ms is None or ts_ms <= 0 or now_ms < ts_ms:
            return -1
        return now_ms - ts_ms

    def _freshness_age_ms(self, now_ms: int) -> int:
        ages: list[int] = []
        for field in ("vehicle_speed_mps", "engine_rpm", "coolant_temp_c"):
            age_ms = self._pid_age_ms(field, now_ms)
            if age_ms >= 0:
                ages.append(age_ms)
        if not ages:
            return self._max_value_age_ms + 1
        return min(ages)

    def _link_state(self, now_ms: int) -> str:
        if not self._dependency_available:
            return "missing_pyserial"
        if not self._running:
            return "stopped"
        if self._connected:
            if self._freshness_age_ms(now_ms) > self._max_value_age_ms:
                return "stale"
            return "connected"
        if time.monotonic() < self._next_retry_monotonic:
            return "reconnecting"
        return "disconnected"
