from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import ClassVar

import pytest

from services.telemetryd.sources.obd import (
    Elm327ObdSource,
    _extract_pid_payload,
    _normalize_response_lines,
)


class _FakeSerialPort:
    open_failures_remaining: ClassVar[int] = 0
    fail_on_commands: ClassVar[set[str]] = set()
    responses: ClassVar[dict[str, str]] = {
        "ATZ": "ELM327 v2.1\rOK\r>",
        "ATE0": "OK\r>",
        "ATL0": "OK\r>",
        "ATS0": "OK\r>",
        "ATH0": "OK\r>",
        "ATSP0": "OK\r>",
        "010D": "41 0D 28\r>",
        "010C": "41 0C 1A F8\r>",
        "0105": "41 05 7D\r>",
        "0142": "NO DATA\r>",
    }

    def __init__(
        self,
        port: str,
        *,
        baudrate: int,
        timeout: float,
        write_timeout: float,
    ) -> None:
        del port
        del baudrate
        del timeout
        del write_timeout
        if self.__class__.open_failures_remaining > 0:
            self.__class__.open_failures_remaining -= 1
            raise OSError("open_failed")
        self._last_command = ""

    def reset_input_buffer(self) -> None:
        return None

    def write(self, payload: bytes) -> None:
        self._last_command = payload.decode("ascii", errors="ignore").strip().upper()

    def flush(self) -> None:
        return None

    def read_until(self, delimiter: bytes) -> bytes:
        del delimiter
        if self._last_command in self.__class__.fail_on_commands:
            raise OSError("read_failed")
        response = self.__class__.responses.get(self._last_command, "NO DATA\r>")
        return response.encode("ascii")

    def close(self) -> None:
        return None


class _FakeSerialModule:
    Serial = _FakeSerialPort


def test_extract_pid_payload_handles_spaced_and_compact_formats() -> None:
    spaced = _normalize_response_lines("41 0C 1A F8\r>")
    compact = _normalize_response_lines("410D28\r>")
    assert _extract_pid_payload(spaced, "0C") == [0x1A, 0xF8]
    assert _extract_pid_payload(compact, "0D") == [0x28]


def test_elm327_obd_source_reads_and_publishes_pid_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("services.telemetryd.sources.obd.serial", _FakeSerialModule())
    _FakeSerialPort.open_failures_remaining = 0
    _FakeSerialPort.fail_on_commands = set()

    async def _run() -> None:
        source = Elm327ObdSource(
            device=Path("/tmp/fake-obd"),
            interval_s=0.0,
            command_timeout_s=0.1,
            reconnect_backoff_initial_s=0.01,
            reconnect_backoff_max_s=0.02,
            max_value_age_ms=5000,
        )
        assert await source.probe()
        await source.start()

        frame = await source.read()
        assert "vehicle_speed_mps" in frame.values

        # Read enough cycles to cover round-robin PID polling.
        for _ in range(5):
            frame = await source.read()
        assert "engine_rpm" in frame.values
        assert "coolant_temp_c" in frame.values

        diagnostics = source.diagnostics()
        assert diagnostics["connected"] is True
        assert int(diagnostics["pid_success_count"]) > 0
        assert diagnostics["link_state"] in {"connected", "stale"}

        await source.stop()
        assert await source.health() == "stopped"

    asyncio.run(_run())


def test_elm327_obd_source_retries_after_initial_connect_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("services.telemetryd.sources.obd.serial", _FakeSerialModule())
    _FakeSerialPort.open_failures_remaining = 1
    _FakeSerialPort.fail_on_commands = set()

    async def _run() -> None:
        source = Elm327ObdSource(
            device=Path("/tmp/fake-obd"),
            interval_s=0.0,
            command_timeout_s=0.1,
            reconnect_backoff_initial_s=0.01,
            reconnect_backoff_max_s=0.02,
            max_value_age_ms=5000,
        )
        await source.start()
        first = await source.read()
        assert "vehicle_speed_mps" not in first.values

        second = first
        deadline = time.monotonic() + 0.25
        while time.monotonic() < deadline:
            await asyncio.sleep(0.02)
            second = await source.read()
            if "vehicle_speed_mps" in second.values:
                break
        assert "vehicle_speed_mps" in second.values

        diagnostics = source.diagnostics()
        assert int(diagnostics["reconnect_attempts"]) >= 1
        assert diagnostics["connected"] is True
        await source.stop()

    asyncio.run(_run())
