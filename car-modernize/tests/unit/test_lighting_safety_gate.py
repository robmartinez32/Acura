from __future__ import annotations

import json
from pathlib import Path

from services.lightingd.main import (
    HAS_PROTO_GRPC,
    _apply_driving_safety_gate,
    _static_mode_value,
)

if HAS_PROTO_GRPC:
    import vehicle_pb2  # type: ignore[import-not-found]


def _unsafe_mode_rainbow() -> int:
    if HAS_PROTO_GRPC:
        return int(vehicle_pb2.LIGHTING_MODE_RAINBOW)
    return 3


def test_lighting_gate_blocks_unsafe_mode_while_moving(tmp_path: Path) -> None:
    telemetry_snapshot = tmp_path / "telemetry_snapshot.json"
    telemetry_snapshot.write_text(
        json.dumps({"vehicle_speed_mps": {"value": 8.0}}),
        encoding="utf-8",
    )

    decision = _apply_driving_safety_gate(
        mode=_unsafe_mode_rainbow(),
        brightness=0.8,
        r=10,
        g=20,
        b=30,
        allow_while_driving=False,
        config={
            "driving_speed_threshold_mps": 1.0,
            "safe_mode_brightness_cap": 0.2,
            "safe_mode_r": 1,
            "safe_mode_g": 2,
            "safe_mode_b": 3,
        },
        telemetry_snapshot_path=telemetry_snapshot,
    )

    assert decision["safety_override"] is True
    assert int(decision["mode"]) == _static_mode_value()
    assert float(decision["brightness"]) == 0.2
    assert int(decision["r"]) == 1
    assert int(decision["g"]) == 2
    assert int(decision["b"]) == 3
    assert decision["safety_reason"] == "unsafe_mode_blocked_while_moving"


def test_lighting_gate_allows_explicit_unsafe_mode_while_moving(tmp_path: Path) -> None:
    telemetry_snapshot = tmp_path / "telemetry_snapshot.json"
    telemetry_snapshot.write_text(
        json.dumps({"vehicle_speed_mps": {"value": 8.0}}),
        encoding="utf-8",
    )

    decision = _apply_driving_safety_gate(
        mode=_unsafe_mode_rainbow(),
        brightness=0.5,
        r=100,
        g=110,
        b=120,
        allow_while_driving=True,
        config={"driving_speed_threshold_mps": 1.0},
        telemetry_snapshot_path=telemetry_snapshot,
    )

    assert decision["safety_override"] is False
    assert int(decision["mode"]) == _unsafe_mode_rainbow()
    assert decision["unsafe_mode_enabled"] is True


def test_lighting_gate_fails_safe_when_telemetry_missing(tmp_path: Path) -> None:
    telemetry_snapshot = tmp_path / "missing_snapshot.json"

    decision = _apply_driving_safety_gate(
        mode=_unsafe_mode_rainbow(),
        brightness=0.7,
        r=10,
        g=20,
        b=30,
        allow_while_driving=False,
        config={"assume_moving_on_telemetry_loss": True},
        telemetry_snapshot_path=telemetry_snapshot,
    )

    assert decision["safety_override"] is True
    assert decision["safety_reason"] == "unsafe_mode_blocked_telemetry_unknown"
