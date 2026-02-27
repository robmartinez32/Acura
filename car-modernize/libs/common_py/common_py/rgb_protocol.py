from __future__ import annotations

from dataclasses import dataclass
from typing import Final

FRAME_START: Final[int] = 0xA5
PROTOCOL_VERSION: Final[int] = 0x01

MSG_SET_MODE: Final[int] = 0x10
MSG_ACK: Final[int] = 0x90

ACK_STATUS_OK: Final[int] = 0
ACK_STATUS_UNSUPPORTED: Final[int] = 1
ACK_STATUS_PAYLOAD_ERROR: Final[int] = 2

_HEADER_SIZE: Final[int] = 7
_CRC_SIZE: Final[int] = 2
_MIN_FRAME_SIZE: Final[int] = _HEADER_SIZE + _CRC_SIZE


@dataclass(frozen=True)
class RGBFrame:
    msg_type: int
    seq: int
    payload: bytes


@dataclass(frozen=True)
class RGBSetModePayload:
    mode: int
    brightness: int
    r: int
    g: int
    b: int
    allow_while_driving: bool
    unsafe_mode_enabled: bool


@dataclass(frozen=True)
class RGBAckPayload:
    status_code: int
    mode: int
    brightness: int
    r: int
    g: int
    b: int
    fault_flags: int


def _clamp_u8(value: int) -> int:
    return max(0, min(255, int(value)))


def crc16_ccitt(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= (byte & 0xFF) << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return crc


def encode_frame(msg_type: int, seq: int, payload: bytes = b"") -> bytes:
    msg_type_u8 = _clamp_u8(msg_type)
    seq_u16 = int(seq) & 0xFFFF
    payload_bytes = bytes(payload)
    payload_len = len(payload_bytes)
    if payload_len > 0xFFFF:
        raise ValueError("payload too large")

    body = bytearray()
    body.append(PROTOCOL_VERSION)
    body.append(msg_type_u8)
    body.extend(payload_len.to_bytes(2, "big"))
    body.extend(seq_u16.to_bytes(2, "big"))
    body.extend(payload_bytes)

    crc = crc16_ccitt(bytes(body))
    frame = bytearray()
    frame.append(FRAME_START)
    frame.extend(body)
    frame.extend(crc.to_bytes(2, "big"))
    return bytes(frame)


class RGBFrameDecoder:
    def __init__(self) -> None:
        self._buffer = bytearray()
        self.dropped_bytes = 0
        self.decode_errors = 0

    def reset(self) -> None:
        self._buffer.clear()
        self.dropped_bytes = 0
        self.decode_errors = 0

    def feed(self, data: bytes) -> list[RGBFrame]:
        self._buffer.extend(data)
        frames: list[RGBFrame] = []

        while len(self._buffer) >= _MIN_FRAME_SIZE:
            if self._buffer[0] != FRAME_START:
                start_idx = self._buffer.find(FRAME_START)
                if start_idx < 0:
                    self.dropped_bytes += len(self._buffer)
                    self._buffer.clear()
                    break
                self.dropped_bytes += start_idx
                del self._buffer[:start_idx]
                if len(self._buffer) < _MIN_FRAME_SIZE:
                    break

            version = self._buffer[1]
            if version != PROTOCOL_VERSION:
                self.decode_errors += 1
                self.dropped_bytes += 1
                del self._buffer[0]
                continue

            payload_len = int.from_bytes(self._buffer[3:5], "big")
            frame_len = _HEADER_SIZE + payload_len + _CRC_SIZE
            if len(self._buffer) < frame_len:
                break

            frame = bytes(self._buffer[:frame_len])
            del self._buffer[:frame_len]

            expected_crc = int.from_bytes(frame[-2:], "big")
            actual_crc = crc16_ccitt(frame[1:-2])
            if expected_crc != actual_crc:
                self.decode_errors += 1
                continue

            msg_type = int(frame[2])
            seq = int.from_bytes(frame[5:7], "big")
            payload = frame[7:-2]
            frames.append(RGBFrame(msg_type=msg_type, seq=seq, payload=payload))

        return frames


def build_set_mode_payload(
    *,
    mode: int,
    brightness: int,
    r: int,
    g: int,
    b: int,
    allow_while_driving: bool,
    unsafe_mode_enabled: bool,
) -> bytes:
    flags = 0
    if allow_while_driving:
        flags |= 0x01
    if unsafe_mode_enabled:
        flags |= 0x02

    return bytes(
        [
            _clamp_u8(mode),
            _clamp_u8(brightness),
            _clamp_u8(r),
            _clamp_u8(g),
            _clamp_u8(b),
            flags,
            0,
            0,
        ]
    )


def parse_set_mode_payload(payload: bytes) -> RGBSetModePayload:
    if len(payload) < 8:
        raise ValueError("set-mode payload too short")
    allow_while_driving = bool(payload[5] & 0x01)
    unsafe_mode_enabled = bool(payload[5] & 0x02)
    return RGBSetModePayload(
        mode=int(payload[0]),
        brightness=int(payload[1]),
        r=int(payload[2]),
        g=int(payload[3]),
        b=int(payload[4]),
        allow_while_driving=allow_while_driving,
        unsafe_mode_enabled=unsafe_mode_enabled,
    )


def build_ack_payload(
    *,
    status_code: int,
    mode: int,
    brightness: int,
    r: int,
    g: int,
    b: int,
    fault_flags: int,
) -> bytes:
    return bytes(
        [
            _clamp_u8(status_code),
            _clamp_u8(mode),
            _clamp_u8(brightness),
            _clamp_u8(r),
            _clamp_u8(g),
            _clamp_u8(b),
            _clamp_u8(fault_flags),
            0,
        ]
    )


def parse_ack_payload(payload: bytes) -> RGBAckPayload:
    if len(payload) < 8:
        raise ValueError("ack payload too short")
    return RGBAckPayload(
        status_code=int(payload[0]),
        mode=int(payload[1]),
        brightness=int(payload[2]),
        r=int(payload[3]),
        g=int(payload[4]),
        b=int(payload[5]),
        fault_flags=int(payload[6]),
    )
