from __future__ import annotations

import os

from common_py.rgb_protocol import (
    MSG_ACK,
    MSG_SET_MODE,
    RGBFrameDecoder,
    build_ack_payload,
    build_set_mode_payload,
    encode_frame,
    parse_ack_payload,
    parse_set_mode_payload,
)


def test_rgb_frame_round_trip() -> None:
    payload = build_set_mode_payload(
        mode=3,
        brightness=120,
        r=10,
        g=20,
        b=30,
        allow_while_driving=False,
        unsafe_mode_enabled=False,
    )
    frame = encode_frame(MSG_SET_MODE, 7, payload)
    decoder = RGBFrameDecoder()
    decoded = decoder.feed(frame)

    assert len(decoded) == 1
    item = decoded[0]
    assert item.msg_type == MSG_SET_MODE
    assert item.seq == 7
    parsed = parse_set_mode_payload(item.payload)
    assert parsed.mode == 3
    assert parsed.brightness == 120
    assert parsed.r == 10
    assert parsed.g == 20
    assert parsed.b == 30


def test_decoder_skips_noise_and_bad_crc() -> None:
    good_payload = build_ack_payload(
        status_code=0,
        mode=1,
        brightness=32,
        r=8,
        g=8,
        b=8,
        fault_flags=0,
    )
    good_frame = encode_frame(MSG_ACK, 12, good_payload)
    bad_frame = bytearray(encode_frame(MSG_ACK, 13, good_payload))
    bad_frame[-1] ^= 0x5A

    stream = os.urandom(9) + bytes(bad_frame) + good_frame
    decoder = RGBFrameDecoder()
    decoded = decoder.feed(stream)

    assert len(decoded) == 1
    assert decoded[0].seq == 12
    assert decoder.decode_errors >= 1
    assert decoder.dropped_bytes >= 1


def test_ack_payload_round_trip() -> None:
    payload = build_ack_payload(
        status_code=2,
        mode=5,
        brightness=44,
        r=1,
        g=2,
        b=3,
        fault_flags=9,
    )
    parsed = parse_ack_payload(payload)
    assert parsed.status_code == 2
    assert parsed.mode == 5
    assert parsed.brightness == 44
    assert parsed.r == 1
    assert parsed.g == 2
    assert parsed.b == 3
    assert parsed.fault_flags == 9
