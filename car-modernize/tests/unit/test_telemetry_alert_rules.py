from __future__ import annotations

import vehicle_pb2  # type: ignore[import-not-found]

from services.telemetryd.main import (
    _apply_fuel_jump_clamp,
    _evaluate_alert_rules,
)
from services.telemetryd.sources import SensorFrame


def _snapshot(
    *,
    speed_mps: float,
    rpm: float,
    coolant_c: float,
    battery_v: float,
) -> vehicle_pb2.TelemetrySnapshot:
    snapshot = vehicle_pb2.TelemetrySnapshot()
    snapshot.vehicle_speed_mps.value = speed_mps
    snapshot.engine_rpm.value = rpm
    snapshot.coolant_temp_c.value = coolant_c
    snapshot.battery_voltage_v.value = battery_v
    return snapshot


def test_apply_fuel_jump_clamp_limits_large_jumps() -> None:
    state: dict[str, object] = {
        "_fuel_last_ts_ms": 1_000,
        "_fuel_last_value": 40.0,
    }
    frames = [
        SensorFrame(
            source="simulated_analog_frontend",
            timestamp_ms=1_100,
            values={"fuel_level_pct": 55.0},
            confidence={"fuel_level_pct": 0.8},
        )
    ]
    clamped_frames = _apply_fuel_jump_clamp(
        frames,
        state,
        {"fuel_jump_clamp_pct_per_s": 5.0},
        now_ms=1_100,
    )
    value = clamped_frames[0].values["fuel_level_pct"]
    assert value < 55.0
    assert bool(state.get("fuel_jump_clamped", False)) is True


def test_evaluate_alert_rules_queues_low_voltage_and_tach_lost() -> None:
    state: dict[str, object] = {"pending_alerts": []}
    snapshot = _snapshot(
        speed_mps=8.0,
        rpm=0.0,
        coolant_c=85.0,
        battery_v=11.2,
    )
    config = {
        "low_voltage_threshold_v": 11.8,
        "low_voltage_hold_ms": 0,
        "tach_lost_speed_threshold_mps": 2.0,
        "tach_lost_rpm_threshold": 120.0,
        "tach_lost_hold_ms": 0,
        "alert_cooldown_ms": 0,
    }
    _evaluate_alert_rules(config, snapshot, state, now_ms=2_000)
    pending_alerts = state["pending_alerts"]
    assert isinstance(pending_alerts, list)
    codes = {alert.code for alert in pending_alerts}
    assert "LOW_VOLTAGE" in codes
    assert "TACH_SIGNAL_LOST" in codes


def test_evaluate_alert_rules_queues_overheat() -> None:
    state: dict[str, object] = {"pending_alerts": []}
    snapshot = _snapshot(
        speed_mps=0.0,
        rpm=900.0,
        coolant_c=120.0,
        battery_v=13.4,
    )
    config = {
        "overheat_threshold_c": 105.0,
        "overheat_hold_ms": 0,
        "alert_cooldown_ms": 0,
    }
    _evaluate_alert_rules(config, snapshot, state, now_ms=3_000)
    pending_alerts = state["pending_alerts"]
    assert isinstance(pending_alerts, list)
    assert any(alert.code == "OVERHEAT" for alert in pending_alerts)
