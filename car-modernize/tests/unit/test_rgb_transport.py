from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable
from typing import Any

from services.lightingd.rgb_transport import RGBTransportClient


def _logger() -> logging.Logger:
    logger = logging.getLogger("test-rgb-transport")
    logger.handlers.clear()
    logger.addHandler(logging.NullHandler())
    return logger


def _run(coro: Awaitable[dict[str, Any]]) -> dict[str, Any]:
    try:
        old_loop = asyncio.get_event_loop()
    except RuntimeError:
        old_loop = asyncio.new_event_loop()
        asyncio.set_event_loop(old_loop)

    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()
        asyncio.set_event_loop(old_loop)


def test_rgb_transport_loopback_acknowledges_commands() -> None:
    transport = RGBTransportClient({"rgb_transport_backend": "loopback"}, _logger())
    result = _run(
        transport.apply_command(
            mode=3,
            brightness=0.4,
            r=10,
            g=20,
            b=30,
            allow_while_driving=False,
            unsafe_mode_enabled=False,
        )
    )
    snapshot = transport.status_snapshot()
    transport.close()

    assert result["ok"] is True
    assert snapshot["transport_backend"] == "loopback"
    assert int(snapshot["transport_tx_count"]) == 1
    assert int(snapshot["transport_ack_count"]) == 1
    assert snapshot["transport_link_state"] == "online"


def test_rgb_transport_serial_without_dependency_reports_error() -> None:
    transport = RGBTransportClient(
        {
            "rgb_transport_backend": "serial",
            "rgb_reconnect_backoff_initial_s": 0.01,
        },
        _logger(),
    )
    result = _run(
        transport.apply_command(
            mode=1,
            brightness=0.1,
            r=5,
            g=5,
            b=5,
            allow_while_driving=False,
            unsafe_mode_enabled=False,
        )
    )
    snapshot = transport.status_snapshot()
    transport.close()

    assert bool(result["ok"]) is False or bool(result.get("transport_skipped", False)) is True
    assert snapshot["transport_backend"] == "serial"
    assert int(snapshot["transport_error_count"]) >= 1
