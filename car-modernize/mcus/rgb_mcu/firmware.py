from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

from common_py.rgb_protocol import (
    ACK_STATUS_OK,
    ACK_STATUS_PAYLOAD_ERROR,
    ACK_STATUS_UNSUPPORTED,
    MSG_ACK,
    MSG_SET_MODE,
    RGBFrame,
    RGBFrameDecoder,
    build_ack_payload,
    encode_frame,
    parse_set_mode_payload,
)


@dataclass
class RGBMCUState:
    mode: int
    brightness: int
    r: int
    g: int
    b: int
    watchdog_fallback_active: bool


class RGBMCUFirmware:
    def __init__(
        self,
        *,
        watchdog_timeout_s: float = 2.0,
        safe_mode: int = 1,
        safe_brightness: int = 32,
        safe_r: int = 8,
        safe_g: int = 8,
        safe_b: int = 8,
    ) -> None:
        self._decoder = RGBFrameDecoder()
        self._watchdog_timeout_s = float(watchdog_timeout_s)
        self._safe_mode = int(safe_mode) & 0xFF
        self._safe_brightness = int(safe_brightness) & 0xFF
        self._safe_r = int(safe_r) & 0xFF
        self._safe_g = int(safe_g) & 0xFF
        self._safe_b = int(safe_b) & 0xFF
        self._last_command_monotonic = time.monotonic()
        self._watchdog_fallback_active = False
        self._state = RGBMCUState(
            mode=self._safe_mode,
            brightness=self._safe_brightness,
            r=self._safe_r,
            g=self._safe_g,
            b=self._safe_b,
            watchdog_fallback_active=False,
        )

    @property
    def state(self) -> RGBMCUState:
        return self._state

    def process_bytes(self, data: bytes) -> bytes:
        response = bytearray()
        for frame in self._decoder.feed(data):
            response.extend(self._handle_frame(frame))
        return bytes(response)

    def tick(self, now_monotonic: float | None = None) -> bool:
        now = time.monotonic() if now_monotonic is None else float(now_monotonic)
        expired = (now - self._last_command_monotonic) > self._watchdog_timeout_s
        if not expired:
            return False
        if self._watchdog_fallback_active:
            return False

        self._watchdog_fallback_active = True
        self._state = RGBMCUState(
            mode=self._safe_mode,
            brightness=self._safe_brightness,
            r=self._safe_r,
            g=self._safe_g,
            b=self._safe_b,
            watchdog_fallback_active=True,
        )
        return True

    def snapshot(self) -> dict[str, Any]:
        return {
            "mode": self._state.mode,
            "brightness": self._state.brightness,
            "r": self._state.r,
            "g": self._state.g,
            "b": self._state.b,
            "watchdog_fallback_active": self._state.watchdog_fallback_active,
            "decoder_dropped_bytes": self._decoder.dropped_bytes,
            "decoder_decode_errors": self._decoder.decode_errors,
        }

    def _handle_frame(self, frame: RGBFrame) -> bytes:
        if frame.msg_type != MSG_SET_MODE:
            payload = build_ack_payload(
                status_code=ACK_STATUS_UNSUPPORTED,
                mode=self._state.mode,
                brightness=self._state.brightness,
                r=self._state.r,
                g=self._state.g,
                b=self._state.b,
                fault_flags=0x01,
            )
            return encode_frame(MSG_ACK, frame.seq, payload)

        try:
            command = parse_set_mode_payload(frame.payload)
        except ValueError:
            payload = build_ack_payload(
                status_code=ACK_STATUS_PAYLOAD_ERROR,
                mode=self._state.mode,
                brightness=self._state.brightness,
                r=self._state.r,
                g=self._state.g,
                b=self._state.b,
                fault_flags=0x02,
            )
            return encode_frame(MSG_ACK, frame.seq, payload)

        self._watchdog_fallback_active = False
        self._last_command_monotonic = time.monotonic()
        self._state = RGBMCUState(
            mode=command.mode,
            brightness=command.brightness,
            r=command.r,
            g=command.g,
            b=command.b,
            watchdog_fallback_active=False,
        )
        payload = build_ack_payload(
            status_code=ACK_STATUS_OK,
            mode=self._state.mode,
            brightness=self._state.brightness,
            r=self._state.r,
            g=self._state.g,
            b=self._state.b,
            fault_flags=0,
        )
        return encode_frame(MSG_ACK, frame.seq, payload)
