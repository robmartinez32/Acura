from __future__ import annotations

import time

from common_py.rgb_protocol import (
    ACK_STATUS_OK,
    MSG_SET_MODE,
    RGBFrameDecoder,
    build_set_mode_payload,
    encode_frame,
    parse_ack_payload,
)

from mcus.rgb_mcu.firmware import RGBMCUFirmware


def test_rgb_mcu_firmware_applies_set_mode_and_acks() -> None:
    firmware = RGBMCUFirmware()
    command_payload = build_set_mode_payload(
        mode=3,
        brightness=100,
        r=11,
        g=22,
        b=33,
        allow_while_driving=False,
        unsafe_mode_enabled=False,
    )
    frame = encode_frame(MSG_SET_MODE, 42, command_payload)
    response = firmware.process_bytes(frame)

    decoder = RGBFrameDecoder()
    decoded = decoder.feed(response)
    assert len(decoded) == 1
    ack = parse_ack_payload(decoded[0].payload)
    assert ack.status_code == ACK_STATUS_OK
    assert ack.mode == 3
    assert ack.brightness == 100
    assert ack.r == 11
    assert ack.g == 22
    assert ack.b == 33


def test_rgb_mcu_watchdog_fallback() -> None:
    firmware = RGBMCUFirmware(
        watchdog_timeout_s=0.1,
        safe_mode=1,
        safe_brightness=20,
        safe_r=7,
        safe_g=7,
        safe_b=7,
    )
    triggered = firmware.tick(now_monotonic=time.monotonic() + 1.0)
    assert triggered is True
    state = firmware.state
    assert state.watchdog_fallback_active is True
    assert state.mode == 1
    assert state.brightness == 20
