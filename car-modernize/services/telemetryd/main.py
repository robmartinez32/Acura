from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from common_py import (
    DEFAULT_HEALTH_SOCKET,
    HAS_GRPC,
    ServiceRuntime,
    ServiceRuntimeConfig,
    query_diagd_health,
)

from services.telemetryd.sources import (
    AnalogCalibrationProfile,
    Elm327ObdSource,
    SensorFrame,
    SensorSource,
    SimulatedAnalogFrontendSource,
    SimulatedGpsSource,
    SimulatedImuSource,
    SimulatedObdSource,
    SourceManager,
    load_analog_calibration,
)

SERVICE_NAME = "telemetryd"
DEFAULT_GRPC_SOCKET = Path("/run/retrocar/telemetryd.grpc.sock")
DEFAULT_SNAPSHOT_JSON = Path("/run/retrocar/telemetry_snapshot.json")
GRPC_UNAVAILABLE_MSG = (
    "gRPC modules unavailable; telemetry and health servers remain unavailable "
    "until stubs are generated"
)

if HAS_GRPC:
    try:
        import grpc  # type: ignore[import-untyped]
        import vehicle_pb2  # type: ignore[import-not-found]
        import vehicle_pb2_grpc  # type: ignore[import-not-found]

        HAS_PROTO_GRPC = True
    except ImportError:
        HAS_PROTO_GRPC = False
else:
    HAS_PROTO_GRPC = False

OBD_OVERRIDE_MIN_CONFIDENCE = 0.8
OBD_OVERRIDE_FIELDS = {
    "vehicle_speed_mps",
    "engine_rpm",
    "coolant_temp_c",
    "battery_voltage_v",
}


def _config_bool(config: Mapping[str, Any], key: str, default: bool) -> bool:
    value = config.get(key, default)
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return bool(value)


def _config_int(config: Mapping[str, Any], key: str, default: int) -> int:
    value = config.get(key, default)
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _config_float(config: Mapping[str, Any], key: str, default: float) -> float:
    value = config.get(key, default)
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _config_text(config: Mapping[str, Any], key: str, default: str) -> str:
    value = config.get(key, default)
    if isinstance(value, str):
        text = value.strip()
        if text:
            return text
    return default


def build_source_manager(config: Mapping[str, Any], logger: logging.Logger) -> SourceManager:
    sources: list[SensorSource] = []
    analog_enabled = _config_bool(config, "enable_simulated_analog_frontend", False)
    source_read_timeout_s = _config_float(config, "source_read_timeout_s", 1.0)

    if _config_bool(config, "enable_simulated_sources", True):
        gps_interval = _config_float(config, "simulated_gps_interval_s", 0.2)
        imu_interval = _config_float(config, "simulated_imu_interval_s", 0.1)
        sources.extend(
            [
                SimulatedGpsSource(interval_s=gps_interval),
                SimulatedImuSource(interval_s=imu_interval),
            ]
        )

    if analog_enabled:
        analog_interval = _config_float(config, "simulated_analog_interval_s", 0.2)
        calibration_path_value = config.get("analog_calibration_path")
        calibration_path = (
            Path(str(calibration_path_value))
            if isinstance(calibration_path_value, str) and calibration_path_value.strip()
            else None
        )
        calibration = (
            load_analog_calibration(calibration_path)
            if calibration_path is not None
            else AnalogCalibrationProfile()
        )
        sources.append(
            SimulatedAnalogFrontendSource(
                interval_s=analog_interval,
                calibration=calibration,
            )
        )

    obd_backend = _config_text(config, "obd_backend", "disabled").lower()
    if obd_backend == "disabled" and _config_bool(config, "enable_simulated_obd_source", False):
        obd_backend = "simulated"

    if obd_backend == "simulated":
        obd_interval = _config_float(
            config,
            "obd_interval_s",
            _config_float(config, "simulated_obd_interval_s", 0.1),
        )
        sources.append(SimulatedObdSource(interval_s=obd_interval))
    elif obd_backend in {"elm327_serial", "elm327", "serial"}:
        obd_interval = _config_float(config, "obd_interval_s", 0.1)
        obd_device = _config_text(config, "obd_serial_device", "/dev/ttyUSB0")
        obd_baud = _config_int(config, "obd_serial_baud_rate", 38400)
        obd_timeout = _config_float(config, "obd_command_timeout_s", 0.25)
        obd_backoff_initial = _config_float(
            config,
            "obd_reconnect_backoff_initial_s",
            0.5,
        )
        obd_backoff_max = _config_float(config, "obd_reconnect_backoff_max_s", 8.0)
        obd_max_age_ms = _config_int(config, "obd_pid_max_age_ms", 3000)
        sources.append(
            Elm327ObdSource(
                device=Path(obd_device),
                baud_rate=obd_baud,
                interval_s=obd_interval,
                command_timeout_s=obd_timeout,
                reconnect_backoff_initial_s=obd_backoff_initial,
                reconnect_backoff_max_s=obd_backoff_max,
                max_value_age_ms=obd_max_age_ms,
                logger=logger,
            )
        )
    elif obd_backend not in {"disabled", ""}:
        logger.warning(
            "unsupported obd backend '%s'; disabling obd source",
            obd_backend,
        )

    if not sources:
        logger.warning(
            "no telemetry sources configured; service loop will emit empty telemetry state"
        )
    else:
        logger.info(
            "telemetry source configuration",
            extra={
                "analog_enabled": analog_enabled,
                "obd_backend": obd_backend,
                "source_count": len(sources),
                "source_read_timeout_s": source_read_timeout_s,
            },
        )

    return SourceManager(
        sources=sources,
        logger=logger,
        read_timeout_s=source_read_timeout_s,
    )


def _source_priority(field: str, source: str) -> int:
    source_name = source.lower()
    if field in {"vehicle_speed_mps", "engine_rpm", "coolant_temp_c", "battery_voltage_v"}:
        if "obd" in source_name:
            return 4
    if field in {"vehicle_speed_mps", "gps_speed_mps", "lat", "lon"} and "gps" in source_name:
        return 3
    if field in {"engine_rpm", "coolant_temp_c", "fuel_level_pct", "battery_voltage_v"} and (
        "analog_frontend" in source_name
    ):
        return 2
    if "imu" in source_name:
        return 1
    return 0


def _frame_value(frames: list[SensorFrame], key: str) -> tuple[float, float] | None:
    if key in OBD_OVERRIDE_FIELDS:
        obd_best: tuple[float, float, int] | None = None
        for frame in frames:
            if key not in frame.values:
                continue
            if "obd" not in frame.source.lower():
                continue
            confidence = float(frame.confidence.get(key, 0.0))
            if confidence < OBD_OVERRIDE_MIN_CONFIDENCE:
                continue
            value = float(frame.values[key])
            priority = _source_priority(key, frame.source)
            candidate = (value, confidence, priority)
            if obd_best is None:
                obd_best = candidate
                continue
            if confidence > obd_best[1]:
                obd_best = candidate
                continue
            if confidence == obd_best[1] and priority > obd_best[2]:
                obd_best = candidate
        if obd_best is not None:
            return obd_best[0], obd_best[1]

    best_value: float | None = None
    best_confidence = -1.0
    best_priority = -1

    for frame in frames:
        if key not in frame.values:
            continue
        value = float(frame.values[key])
        confidence = float(frame.confidence.get(key, 0.0))
        priority = _source_priority(key, frame.source)
        if confidence > best_confidence:
            best_value = value
            best_confidence = confidence
            best_priority = priority
            continue
        if confidence == best_confidence and priority > best_priority:
            best_value = value
            best_priority = priority

    if best_value is None:
        return None
    return best_value, best_confidence


def _source_enum(frame: SensorFrame) -> int:
    if "obd" in frame.source:
        return int(vehicle_pb2.SOURCE_TYPE_OBD)
    if frame.source.endswith("gps"):
        return int(vehicle_pb2.SOURCE_TYPE_GPS)
    if frame.source.endswith("imu"):
        return int(vehicle_pb2.SOURCE_TYPE_IMU)
    if "analog_frontend" in frame.source:
        return int(vehicle_pb2.SOURCE_TYPE_ANALOG_FRONTEND)
    return int(vehicle_pb2.SOURCE_TYPE_SIMULATED)


def _apply_scalar(
    frames: list[SensorFrame],
    key: str,
    target: Any,
) -> None:
    scalar = _frame_value(frames, key)
    if scalar is None:
        return
    value, confidence = scalar
    target.value = value
    target.confidence = confidence


def build_snapshot(frames: list[SensorFrame], trip_state: Mapping[str, Any]) -> Any:
    snapshot = vehicle_pb2.TelemetrySnapshot()
    now_ms = int(time.time() * 1000)
    snapshot.timestamp_ms = max((frame.timestamp_ms for frame in frames), default=now_ms)

    source_enums = sorted({_source_enum(frame) for frame in frames})
    snapshot.sources_active.extend(source_enums)

    _apply_scalar(frames, "vehicle_speed_mps", snapshot.vehicle_speed_mps)
    _apply_scalar(frames, "engine_rpm", snapshot.engine_rpm)
    _apply_scalar(frames, "coolant_temp_c", snapshot.coolant_temp_c)
    _apply_scalar(frames, "battery_voltage_v", snapshot.battery_voltage_v)
    _apply_scalar(frames, "fuel_level_pct", snapshot.fuel_level_pct)
    _apply_scalar(frames, "gps_speed_mps", snapshot.gps_speed_mps)
    _apply_scalar(frames, "accel_mps2_x", snapshot.accel_mps2_x)
    _apply_scalar(frames, "accel_mps2_y", snapshot.accel_mps2_y)
    _apply_scalar(frames, "accel_mps2_z", snapshot.accel_mps2_z)
    _apply_scalar(frames, "gyro_rps_x", snapshot.gyro_rps_x)
    _apply_scalar(frames, "gyro_rps_y", snapshot.gyro_rps_y)
    _apply_scalar(frames, "gyro_rps_z", snapshot.gyro_rps_z)

    lat = _frame_value(frames, "lat")
    lon = _frame_value(frames, "lon")
    if lat is not None:
        snapshot.lat = lat[0]
    if lon is not None:
        snapshot.lon = lon[0]
    if lat is not None and lon is not None:
        snapshot.gps_fix_type = vehicle_pb2.GPS_FIX_TYPE_3D
    else:
        snapshot.gps_fix_type = vehicle_pb2.GPS_FIX_TYPE_NONE

    snapshot.trip_distance_m.value = float(trip_state.get("distance_m", 0.0))
    snapshot.trip_distance_m.confidence = 0.6
    snapshot.trip_duration_s.value = float(trip_state.get("duration_s", 0.0))
    snapshot.trip_duration_s.confidence = 0.7
    snapshot.lap_timer_state = (
        vehicle_pb2.LAP_TIMER_STATE_RUNNING
        if bool(trip_state.get("active", False))
        else vehicle_pb2.LAP_TIMER_STATE_IDLE
    )

    return snapshot


def snapshot_to_dict(snapshot: Any, telemetry_state: Mapping[str, Any]) -> dict[str, Any]:
    source_names: list[str] = []
    for source in snapshot.sources_active:
        try:
            source_names.append(vehicle_pb2.SourceType.Name(int(source)))
        except ValueError:
            source_names.append(f"UNKNOWN_{int(source)}")

    return {
        "timestamp_ms": int(snapshot.timestamp_ms),
        "sources_active": source_names,
        "vehicle_speed_mps": {
            "value": float(snapshot.vehicle_speed_mps.value),
            "confidence": float(snapshot.vehicle_speed_mps.confidence),
        },
        "gps_speed_mps": {
            "value": float(snapshot.gps_speed_mps.value),
            "confidence": float(snapshot.gps_speed_mps.confidence),
        },
        "engine_rpm": {
            "value": float(snapshot.engine_rpm.value),
            "confidence": float(snapshot.engine_rpm.confidence),
        },
        "coolant_temp_c": {
            "value": float(snapshot.coolant_temp_c.value),
            "confidence": float(snapshot.coolant_temp_c.confidence),
        },
        "battery_voltage_v": {
            "value": float(snapshot.battery_voltage_v.value),
            "confidence": float(snapshot.battery_voltage_v.confidence),
        },
        "fuel_level_pct": {
            "value": float(snapshot.fuel_level_pct.value),
            "confidence": float(snapshot.fuel_level_pct.confidence),
        },
        "location": {
            "lat": float(snapshot.lat),
            "lon": float(snapshot.lon),
            "gps_fix_type": int(snapshot.gps_fix_type),
        },
        "accel_mps2": {
            "x": float(snapshot.accel_mps2_x.value),
            "y": float(snapshot.accel_mps2_y.value),
            "z": float(snapshot.accel_mps2_z.value),
        },
        "trip": {
            "active": bool(telemetry_state.get("trip_active", False)),
            "distance_m": float(snapshot.trip_distance_m.value),
            "duration_s": float(snapshot.trip_duration_s.value),
            "completed_count": int(telemetry_state.get("completed_trips", 0)),
        },
        "obd": {
            "backend": str(telemetry_state.get("obd_backend", "disabled")),
            "link_state": str(telemetry_state.get("obd_link_state", "disabled")),
            "connected": bool(telemetry_state.get("obd_connected", False)),
            "last_error": str(telemetry_state.get("obd_last_error", "none")),
            "last_poll_latency_ms": float(
                telemetry_state.get("obd_last_poll_latency_ms", 0.0)
            ),
            "pid_speed_age_ms": int(telemetry_state.get("obd_pid_speed_age_ms", -1)),
            "pid_rpm_age_ms": int(telemetry_state.get("obd_pid_rpm_age_ms", -1)),
            "pid_coolant_age_ms": int(telemetry_state.get("obd_pid_coolant_age_ms", -1)),
            "pid_battery_age_ms": int(telemetry_state.get("obd_pid_battery_age_ms", -1)),
            "pid_success_count": int(telemetry_state.get("obd_pid_success_count", 0)),
            "pid_failure_count": int(telemetry_state.get("obd_pid_failure_count", 0)),
        },
    }


def write_snapshot_json(
    snapshot_json_path: Path,
    snapshot: Any,
    telemetry_state: Mapping[str, Any],
) -> None:
    payload = snapshot_to_dict(snapshot, telemetry_state)
    snapshot_json_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = snapshot_json_path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    tmp_path.replace(snapshot_json_path)


def _update_trip_state(
    trip_state: dict[str, Any],
    speed_mps: float,
    now_ms: int,
    start_threshold_mps: float,
    stop_threshold_mps: float,
    stop_hold_ms: int,
) -> None:
    active = bool(trip_state.get("active", False))
    last_sample_ts_ms = int(trip_state.get("last_sample_ts_ms", 0))

    if not active and speed_mps >= start_threshold_mps:
        trip_state["active"] = True
        trip_state["start_ts_ms"] = now_ms
        trip_state["last_move_ts_ms"] = now_ms
        trip_state["distance_m"] = 0.0
        trip_state["duration_s"] = 0.0
        active = True

    if active:
        start_ts_ms = int(trip_state.get("start_ts_ms", now_ms))
        trip_state["duration_s"] = max(0.0, (now_ms - start_ts_ms) / 1000.0)

        if last_sample_ts_ms > 0 and now_ms > last_sample_ts_ms:
            dt_s = (now_ms - last_sample_ts_ms) / 1000.0
            distance_m = float(trip_state.get("distance_m", 0.0)) + max(0.0, speed_mps) * dt_s
            trip_state["distance_m"] = distance_m

        if speed_mps >= stop_threshold_mps:
            trip_state["last_move_ts_ms"] = now_ms
        else:
            last_move_ts_ms = int(trip_state.get("last_move_ts_ms", now_ms))
            if now_ms - last_move_ts_ms >= stop_hold_ms:
                trip_state["active"] = False
                trip_state["completed_count"] = int(trip_state.get("completed_count", 0)) + 1

    trip_state["last_sample_ts_ms"] = now_ms


def _replace_frame_value(
    frame: SensorFrame,
    key: str,
    value: float,
    confidence: float,
) -> SensorFrame:
    values = dict(frame.values)
    confidence_map = dict(frame.confidence)
    values[key] = value
    confidence_map[key] = max(0.0, min(1.0, confidence))
    return SensorFrame(
        source=frame.source,
        timestamp_ms=frame.timestamp_ms,
        values=values,
        confidence=confidence_map,
    )


def _append_alert_if_allowed(
    telemetry_state: dict[str, Any],
    *,
    severity: int,
    code: str,
    message: str,
    now_ms: int,
    cooldown_ms: int,
) -> bool:
    pending_alerts = telemetry_state.setdefault("pending_alerts", [])
    last_emit = telemetry_state.setdefault("_alert_last_emit_ms", {})
    last_emit_ms = int(last_emit.get(code, 0))
    if last_emit_ms > 0 and now_ms - last_emit_ms < cooldown_ms:
        return False

    pending_alerts.append(
        vehicle_pb2.AlertEvent(
            severity=severity,
            code=code,
            message=message,
            timestamp_ms=now_ms,
        )
    )
    last_emit[code] = now_ms
    telemetry_state["alerts_queued_count"] = int(telemetry_state.get("alerts_queued_count", 0)) + 1
    telemetry_state["last_alert_code"] = code
    telemetry_state["last_alert_message"] = message
    telemetry_state["last_alert_ts_ms"] = now_ms
    return True


def _apply_fuel_jump_clamp(
    frames: list[SensorFrame],
    telemetry_state: dict[str, Any],
    config: Mapping[str, Any],
    now_ms: int,
) -> list[SensorFrame]:
    clamp_pct_per_s = float(config.get("fuel_jump_clamp_pct_per_s", 0.8))
    if clamp_pct_per_s <= 0.0:
        return frames

    latest_index = -1
    latest_value = 0.0
    latest_confidence = 0.0
    for index in range(len(frames) - 1, -1, -1):
        frame = frames[index]
        if "fuel_level_pct" not in frame.values:
            continue
        latest_index = index
        latest_value = float(frame.values["fuel_level_pct"])
        latest_confidence = float(frame.confidence.get("fuel_level_pct", 0.0))
        break

    if latest_index < 0:
        return frames

    last_ts_ms = int(telemetry_state.get("_fuel_last_ts_ms", 0))
    last_value = telemetry_state.get("_fuel_last_value")
    telemetry_state["_fuel_last_ts_ms"] = now_ms
    telemetry_state["_fuel_last_value"] = latest_value
    telemetry_state["fuel_jump_clamped"] = False

    if not isinstance(last_value, (int, float)) or last_ts_ms <= 0 or now_ms <= last_ts_ms:
        return frames

    dt_s = (now_ms - last_ts_ms) / 1000.0
    max_delta = max(0.1, clamp_pct_per_s * dt_s)
    delta = latest_value - float(last_value)
    if abs(delta) <= max_delta:
        return frames

    clamped_value = float(last_value) + (max_delta if delta > 0 else -max_delta)
    clamped_confidence = min(latest_confidence, 0.35)
    next_frames = list(frames)
    next_frames[latest_index] = _replace_frame_value(
        frames[latest_index],
        key="fuel_level_pct",
        value=clamped_value,
        confidence=clamped_confidence,
    )
    telemetry_state["_fuel_last_value"] = clamped_value
    telemetry_state["fuel_jump_clamped"] = True
    telemetry_state["fuel_jump_raw_delta_pct"] = delta
    telemetry_state["fuel_jump_clamped_delta_pct"] = clamped_value - float(last_value)
    return next_frames


def _evaluate_alert_rules(
    config: Mapping[str, Any],
    snapshot: Any,
    telemetry_state: dict[str, Any],
    now_ms: int,
) -> None:
    cooldown_ms = int(config.get("alert_cooldown_ms", 10000))

    low_voltage_threshold = float(config.get("low_voltage_threshold_v", 11.8))
    low_voltage_hold_ms = int(config.get("low_voltage_hold_ms", 5000))
    battery_v = float(snapshot.battery_voltage_v.value)
    if battery_v > 0.0 and battery_v < low_voltage_threshold:
        start_ms = int(telemetry_state.get("_low_voltage_start_ms", now_ms))
        telemetry_state["_low_voltage_start_ms"] = start_ms
        if now_ms - start_ms >= low_voltage_hold_ms:
            _append_alert_if_allowed(
                telemetry_state,
                severity=int(vehicle_pb2.SEVERITY_WARN),
                code="LOW_VOLTAGE",
                message=f"Battery voltage low: {battery_v:.2f}V",
                now_ms=now_ms,
                cooldown_ms=cooldown_ms,
            )
    else:
        telemetry_state["_low_voltage_start_ms"] = 0

    overheat_threshold_c = float(config.get("overheat_threshold_c", 108.0))
    overheat_hold_ms = int(config.get("overheat_hold_ms", 3000))
    coolant_c = float(snapshot.coolant_temp_c.value)
    if coolant_c > 0.0 and coolant_c >= overheat_threshold_c:
        start_ms = int(telemetry_state.get("_overheat_start_ms", now_ms))
        telemetry_state["_overheat_start_ms"] = start_ms
        if now_ms - start_ms >= overheat_hold_ms:
            _append_alert_if_allowed(
                telemetry_state,
                severity=int(vehicle_pb2.SEVERITY_CRITICAL),
                code="OVERHEAT",
                message=f"Coolant temperature high: {coolant_c:.1f}C",
                now_ms=now_ms,
                cooldown_ms=cooldown_ms,
            )
    else:
        telemetry_state["_overheat_start_ms"] = 0

    tach_lost_speed_threshold = float(config.get("tach_lost_speed_threshold_mps", 3.0))
    tach_lost_rpm_threshold = float(config.get("tach_lost_rpm_threshold", 200.0))
    tach_lost_hold_ms = int(config.get("tach_lost_hold_ms", 2500))
    speed_mps = float(snapshot.vehicle_speed_mps.value)
    rpm = float(snapshot.engine_rpm.value)
    if speed_mps >= tach_lost_speed_threshold and rpm < tach_lost_rpm_threshold:
        start_ms = int(telemetry_state.get("_tach_lost_start_ms", now_ms))
        telemetry_state["_tach_lost_start_ms"] = start_ms
        if now_ms - start_ms >= tach_lost_hold_ms:
            _append_alert_if_allowed(
                telemetry_state,
                severity=int(vehicle_pb2.SEVERITY_WARN),
                code="TACH_SIGNAL_LOST",
                message=f"Speed {speed_mps:.1f}m/s with RPM {rpm:.0f}",
                now_ms=now_ms,
                cooldown_ms=cooldown_ms,
            )
    else:
        telemetry_state["_tach_lost_start_ms"] = 0

    if bool(telemetry_state.get("fuel_jump_clamped", False)):
        raw_delta = float(telemetry_state.get("fuel_jump_raw_delta_pct", 0.0))
        clamp_delta = float(telemetry_state.get("fuel_jump_clamped_delta_pct", 0.0))
        _append_alert_if_allowed(
            telemetry_state,
            severity=int(vehicle_pb2.SEVERITY_INFO),
            code="FUEL_SENSOR_JUMP_CLAMPED",
            message=(
                f"Fuel jump clamped raw_delta={raw_delta:.2f} "
                f"applied_delta={clamp_delta:.2f}"
            ),
            now_ms=now_ms,
            cooldown_ms=max(2000, cooldown_ms // 2),
        )


def _find_obd_diagnostics(
    source_diagnostics: Mapping[str, Mapping[str, Any]],
) -> Mapping[str, Any]:
    for source_name, diagnostics in source_diagnostics.items():
        if "obd" in source_name.lower():
            return diagnostics
    return {}


def _diag_float(diagnostics: Mapping[str, Any], key: str, default: float) -> float:
    value = diagnostics.get(key, default)
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _diag_int(diagnostics: Mapping[str, Any], key: str, default: int) -> int:
    value = diagnostics.get(key, default)
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


async def service_loop(
    config: Mapping[str, Any],
    health_socket: Path,
    logger: logging.Logger,
    telemetry_state: dict[str, Any],
    snapshot_json_path: Path,
) -> None:
    interval = float(config.get("tick_interval_s", 0.2))
    timeout_s = float(config.get("diagd_timeout_s", 1.5))
    start_threshold_mps = float(config.get("trip_start_speed_mps", 1.0))
    stop_threshold_mps = float(config.get("trip_stop_speed_mps", 0.5))
    stop_hold_ms = int(config.get("trip_stop_hold_ms", 15000))
    telemetry_state["analog_frontend_enabled"] = _config_bool(
        config, "enable_simulated_analog_frontend", False
    )
    initial_obd_backend = _config_text(config, "obd_backend", "disabled").lower()
    if initial_obd_backend == "disabled" and _config_bool(
        config,
        "enable_simulated_obd_source",
        False,
    ):
        initial_obd_backend = "simulated"
    telemetry_state["obd_backend"] = initial_obd_backend
    telemetry_state["obd_source_enabled"] = initial_obd_backend not in {"", "disabled"}
    telemetry_state["obd_link_state"] = "disabled"
    telemetry_state["obd_connected"] = False
    telemetry_state["obd_last_error"] = "none"
    telemetry_state["obd_last_poll_latency_ms"] = 0.0
    telemetry_state["obd_pid_speed_age_ms"] = -1
    telemetry_state["obd_pid_rpm_age_ms"] = -1
    telemetry_state["obd_pid_coolant_age_ms"] = -1
    telemetry_state["obd_pid_battery_age_ms"] = -1
    telemetry_state["obd_pid_success_count"] = 0
    telemetry_state["obd_pid_failure_count"] = 0
    telemetry_state["obd_reconnect_attempts"] = 0
    telemetry_state["obd_next_retry_ms"] = 0
    telemetry_state["obd_current_backoff_s"] = 0.0
    telemetry_state["obd_last_pid"] = "none"
    telemetry_state["analog_calibration_path"] = str(
        config.get("analog_calibration_path", "/etc/retrocar/telemetry_analog_calibration.json")
    )

    source_manager = build_source_manager(config, logger)
    await source_manager.start()
    logger.info("service loop started")

    trip_state: dict[str, Any] = {
        "active": False,
        "distance_m": 0.0,
        "duration_s": 0.0,
        "completed_count": 0,
        "last_sample_ts_ms": 0,
    }
    telemetry_state["snapshot_count"] = 0
    telemetry_state.setdefault("pending_alerts", [])
    telemetry_state.setdefault("alerts_queued_count", 0)
    telemetry_state.setdefault("alerts_emitted_count", 0)

    try:
        while True:
            ok, detail = await query_diagd_health(health_socket, timeout_s, logger)
            frames = await source_manager.collect_once()
            now_ms = int(time.time() * 1000)
            frames = _apply_fuel_jump_clamp(frames, telemetry_state, config, now_ms)
            source_health = await source_manager.health_summary()
            source_diagnostics = await source_manager.diagnostics_summary()
            active_sources = [frame.source for frame in frames]
            obd_diagnostics = _find_obd_diagnostics(source_diagnostics)

            telemetry_state["obd_backend"] = str(
                obd_diagnostics.get("backend", telemetry_state.get("obd_backend", "disabled"))
            )
            telemetry_state["obd_link_state"] = str(
                obd_diagnostics.get("link_state", telemetry_state.get("obd_link_state", "disabled"))
            )
            telemetry_state["obd_connected"] = bool(
                obd_diagnostics.get("connected", False)
            )
            telemetry_state["obd_last_error"] = str(
                obd_diagnostics.get("last_error", telemetry_state.get("obd_last_error", "none"))
            )
            telemetry_state["obd_last_poll_latency_ms"] = _diag_float(
                obd_diagnostics,
                "last_poll_latency_ms",
                float(telemetry_state.get("obd_last_poll_latency_ms", 0.0)),
            )
            telemetry_state["obd_pid_speed_age_ms"] = _diag_int(
                obd_diagnostics,
                "pid_speed_age_ms",
                int(telemetry_state.get("obd_pid_speed_age_ms", -1)),
            )
            telemetry_state["obd_pid_rpm_age_ms"] = _diag_int(
                obd_diagnostics,
                "pid_rpm_age_ms",
                int(telemetry_state.get("obd_pid_rpm_age_ms", -1)),
            )
            telemetry_state["obd_pid_coolant_age_ms"] = _diag_int(
                obd_diagnostics,
                "pid_coolant_age_ms",
                int(telemetry_state.get("obd_pid_coolant_age_ms", -1)),
            )
            telemetry_state["obd_pid_battery_age_ms"] = _diag_int(
                obd_diagnostics,
                "pid_battery_age_ms",
                int(telemetry_state.get("obd_pid_battery_age_ms", -1)),
            )
            telemetry_state["obd_pid_success_count"] = _diag_int(
                obd_diagnostics,
                "pid_success_count",
                int(telemetry_state.get("obd_pid_success_count", 0)),
            )
            telemetry_state["obd_pid_failure_count"] = _diag_int(
                obd_diagnostics,
                "pid_failure_count",
                int(telemetry_state.get("obd_pid_failure_count", 0)),
            )
            telemetry_state["obd_reconnect_attempts"] = _diag_int(
                obd_diagnostics,
                "reconnect_attempts",
                int(telemetry_state.get("obd_reconnect_attempts", 0)),
            )
            telemetry_state["obd_next_retry_ms"] = _diag_int(
                obd_diagnostics,
                "next_retry_ms",
                int(telemetry_state.get("obd_next_retry_ms", 0)),
            )
            telemetry_state["obd_current_backoff_s"] = _diag_float(
                obd_diagnostics,
                "current_backoff_s",
                float(telemetry_state.get("obd_current_backoff_s", 0.0)),
            )
            telemetry_state["obd_last_pid"] = str(
                obd_diagnostics.get("last_pid", telemetry_state.get("obd_last_pid", "none"))
            )

            speed_scalar = _frame_value(frames, "vehicle_speed_mps")
            latest_speed_mps = speed_scalar[0] if speed_scalar is not None else 0.0
            _update_trip_state(
                trip_state=trip_state,
                speed_mps=latest_speed_mps,
                now_ms=now_ms,
                start_threshold_mps=start_threshold_mps,
                stop_threshold_mps=stop_threshold_mps,
                stop_hold_ms=stop_hold_ms,
            )

            snapshot = build_snapshot(frames, trip_state=trip_state)
            _evaluate_alert_rules(config, snapshot, telemetry_state, now_ms)

            telemetry_state["diagd_health_ok"] = ok
            telemetry_state["diagd_detail"] = detail
            telemetry_state["last_probe_ts_ms"] = now_ms
            telemetry_state["active_sources"] = (
                ",".join(active_sources) if active_sources else "none"
            )
            telemetry_state["latest_speed_mps"] = latest_speed_mps
            telemetry_state["source_health"] = source_health
            telemetry_state["source_diagnostics"] = source_diagnostics
            telemetry_state["trip_active"] = bool(trip_state.get("active", False))
            telemetry_state["trip_distance_m"] = float(trip_state.get("distance_m", 0.0))
            telemetry_state["trip_duration_s"] = float(trip_state.get("duration_s", 0.0))
            telemetry_state["completed_trips"] = int(trip_state.get("completed_count", 0))
            telemetry_state["latest_rpm"] = float(snapshot.engine_rpm.value)
            telemetry_state["latest_coolant_c"] = float(snapshot.coolant_temp_c.value)
            telemetry_state["latest_battery_v"] = float(snapshot.battery_voltage_v.value)
            telemetry_state["latest_fuel_pct"] = float(snapshot.fuel_level_pct.value)
            telemetry_state["pending_alert_count"] = len(telemetry_state.get("pending_alerts", []))
            telemetry_state["latest_snapshot"] = snapshot
            telemetry_state["snapshot_count"] = int(telemetry_state.get("snapshot_count", 0)) + 1
            write_snapshot_json(snapshot_json_path, snapshot, telemetry_state)

            logger.info(
                "tick",
                extra={
                    "service": SERVICE_NAME,
                    "interval_s": interval,
                    "diagd_health_ok": ok,
                    "active_sources": active_sources,
                    "latest_speed_mps": round(latest_speed_mps, 3),
                    "obd_link_state": telemetry_state.get("obd_link_state", "disabled"),
                    "trip_active": telemetry_state["trip_active"],
                    "trip_distance_m": round(float(telemetry_state["trip_distance_m"]), 2),
                },
            )
            await asyncio.sleep(interval)
    finally:
        await source_manager.stop()


def build_health_details(telemetry_state: Mapping[str, Any]) -> list[str]:
    source_health = telemetry_state.get("source_health")
    source_health_detail = "none"
    if isinstance(source_health, Mapping):
        parts: list[str] = []
        for source_name in sorted(source_health.keys()):
            parts.append(f"{source_name}:{source_health[source_name]}")
        source_health_detail = ",".join(parts) if parts else "none"

    return [
        "telemetryd telemetry + health endpoint online",
        f"diagd_probe_ok={bool(telemetry_state.get('diagd_health_ok', False))}",
        f"diagd_probe_detail={telemetry_state.get('diagd_detail', 'unknown')}",
        f"last_probe_ts_ms={int(telemetry_state.get('last_probe_ts_ms', 0))}",
        f"active_sources={telemetry_state.get('active_sources', 'none')}",
        f"source_health={source_health_detail}",
        f"latest_speed_mps={float(telemetry_state.get('latest_speed_mps', 0.0)):.2f}",
        f"latest_rpm={float(telemetry_state.get('latest_rpm', 0.0)):.0f}",
        f"latest_coolant_c={float(telemetry_state.get('latest_coolant_c', 0.0)):.1f}",
        f"latest_battery_v={float(telemetry_state.get('latest_battery_v', 0.0)):.2f}",
        f"latest_fuel_pct={float(telemetry_state.get('latest_fuel_pct', 0.0)):.1f}",
        f"fuel_jump_clamped={bool(telemetry_state.get('fuel_jump_clamped', False))}",
        f"pending_alert_count={int(telemetry_state.get('pending_alert_count', 0))}",
        f"alerts_queued_count={int(telemetry_state.get('alerts_queued_count', 0))}",
        f"alerts_emitted_count={int(telemetry_state.get('alerts_emitted_count', 0))}",
        f"last_alert_code={telemetry_state.get('last_alert_code', 'none')}",
        f"analog_frontend_enabled={bool(telemetry_state.get('analog_frontend_enabled', False))}",
        f"obd_source_enabled={bool(telemetry_state.get('obd_source_enabled', False))}",
        f"obd_backend={telemetry_state.get('obd_backend', 'disabled')}",
        f"obd_link_state={telemetry_state.get('obd_link_state', 'disabled')}",
        f"obd_connected={bool(telemetry_state.get('obd_connected', False))}",
        f"obd_last_error={telemetry_state.get('obd_last_error', 'none')}",
        (
            "obd_last_poll_latency_ms="
            f"{float(telemetry_state.get('obd_last_poll_latency_ms', 0.0)):.1f}"
        ),
        f"obd_pid_speed_age_ms={int(telemetry_state.get('obd_pid_speed_age_ms', -1))}",
        f"obd_pid_rpm_age_ms={int(telemetry_state.get('obd_pid_rpm_age_ms', -1))}",
        f"obd_pid_coolant_age_ms={int(telemetry_state.get('obd_pid_coolant_age_ms', -1))}",
        f"obd_pid_battery_age_ms={int(telemetry_state.get('obd_pid_battery_age_ms', -1))}",
        f"obd_pid_success_count={int(telemetry_state.get('obd_pid_success_count', 0))}",
        f"obd_pid_failure_count={int(telemetry_state.get('obd_pid_failure_count', 0))}",
        f"obd_reconnect_attempts={int(telemetry_state.get('obd_reconnect_attempts', 0))}",
        f"obd_next_retry_ms={int(telemetry_state.get('obd_next_retry_ms', 0))}",
        f"obd_last_pid={telemetry_state.get('obd_last_pid', 'none')}",
        f"analog_calibration_path={telemetry_state.get('analog_calibration_path', 'unset')}",
        f"trip_active={bool(telemetry_state.get('trip_active', False))}",
        f"trip_distance_m={float(telemetry_state.get('trip_distance_m', 0.0)):.1f}",
        f"snapshot_count={int(telemetry_state.get('snapshot_count', 0))}",
    ]


if HAS_PROTO_GRPC:
    class HealthServicer(vehicle_pb2_grpc.HealthServiceServicer):  # type: ignore[misc]
        def __init__(self, telemetry_state: Mapping[str, Any]) -> None:
            self._telemetry_state = telemetry_state
            self._version = os.environ.get("RETROCAR_VERSION", "0.1.0")

        def _report(self) -> Any:
            return vehicle_pb2.HealthReport(
                service_name=SERVICE_NAME,
                status=vehicle_pb2.HEALTH_STATUS_LEVEL_OK,
                version=self._version,
                timestamp_ms=int(time.time() * 1000),
                details=build_health_details(self._telemetry_state),
            )

        async def GetHealth(self, request: Any, context: Any) -> Any:  # noqa: N802
            del request
            del context
            return self._report()

        async def WatchHealth(self, request: Any, context: Any) -> Any:  # noqa: N802
            del request
            del context
            while True:
                yield self._report()
                await asyncio.sleep(2.0)


    class TelemetryServicer(vehicle_pb2_grpc.TelemetryServiceServicer):  # type: ignore[misc]
        def __init__(
            self,
            telemetry_state: dict[str, Any],
            stream_interval_s: float,
        ) -> None:
            self._telemetry_state = telemetry_state
            self._stream_interval_s = stream_interval_s

        async def StreamSnapshots(self, request: Any, context: Any) -> Any:  # noqa: N802
            del request
            del context
            while True:
                snapshot = self._telemetry_state.get("latest_snapshot")
                if snapshot is None:
                    snapshot = vehicle_pb2.TelemetrySnapshot(timestamp_ms=int(time.time() * 1000))
                yield snapshot
                await asyncio.sleep(self._stream_interval_s)

        async def StreamAlerts(self, request: Any, context: Any) -> Any:  # noqa: N802
            del request
            del context
            diagd_alert_cooldown_ms = 5000
            last_diagd_alert_ms = 0
            while True:
                pending_alerts = self._telemetry_state.get("pending_alerts")
                if isinstance(pending_alerts, list) and pending_alerts:
                    alert = pending_alerts.pop(0)
                    self._telemetry_state["alerts_emitted_count"] = int(
                        self._telemetry_state.get("alerts_emitted_count", 0)
                    ) + 1
                    self._telemetry_state["pending_alert_count"] = len(pending_alerts)
                    yield alert
                    continue

                if not bool(self._telemetry_state.get("diagd_health_ok", True)):
                    now_ms = int(time.time() * 1000)
                    if now_ms - last_diagd_alert_ms < diagd_alert_cooldown_ms:
                        await asyncio.sleep(max(0.2, self._stream_interval_s))
                        continue
                    last_diagd_alert_ms = now_ms
                    yield vehicle_pb2.AlertEvent(
                        severity=vehicle_pb2.SEVERITY_WARN,
                        code="DIAGD_UNREACHABLE",
                        message="telemetryd cannot reach diagd health endpoint",
                        timestamp_ms=now_ms,
                    )
                await asyncio.sleep(max(0.2, self._stream_interval_s))


async def grpc_server_loop(
    socket_path: Path,
    logger: logging.Logger,
    telemetry_state: dict[str, Any],
    stream_interval_s: float,
) -> None:
    if not HAS_PROTO_GRPC:
        raise RuntimeError("gRPC dependencies unavailable")

    socket_path.parent.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(FileNotFoundError):
        socket_path.unlink()

    server = grpc.aio.server(options=(("grpc.so_reuseport", 0),))
    vehicle_pb2_grpc.add_HealthServiceServicer_to_server(HealthServicer(telemetry_state), server)
    vehicle_pb2_grpc.add_TelemetryServiceServicer_to_server(
        TelemetryServicer(telemetry_state=telemetry_state, stream_interval_s=stream_interval_s),
        server,
    )

    bound_port = server.add_insecure_port(f"unix://{socket_path}")
    if bound_port == 0:
        raise RuntimeError(f"failed to bind UDS socket: {socket_path}")

    await server.start()
    logger.info("gRPC telemetry server started", extra={"socket_path": str(socket_path)})
    try:
        await server.wait_for_termination()
    finally:
        await server.stop(grace=3)
        with contextlib.suppress(FileNotFoundError):
            socket_path.unlink()


def parse_args() -> tuple[Path, Path, Path, Path, Path]:
    parser = ServiceRuntime.build_arg_parser(SERVICE_NAME)
    parser.add_argument(
        "--health-socket",
        type=Path,
        default=DEFAULT_HEALTH_SOCKET,
        help="diagd health UDS path",
    )
    parser.add_argument(
        "--grpc-socket",
        type=Path,
        default=DEFAULT_GRPC_SOCKET,
        help="Unix socket path for telemetryd gRPC services",
    )
    parser.add_argument(
        "--snapshot-json",
        type=Path,
        default=DEFAULT_SNAPSHOT_JSON,
        help="JSON file path for latest telemetry snapshot",
    )
    args = parser.parse_args()
    return (
        args.config,
        args.heartbeat_path,
        args.health_socket,
        args.grpc_socket,
        args.snapshot_json,
    )


async def async_main() -> int:
    config_path, heartbeat_path, health_socket, grpc_socket, snapshot_json_path = parse_args()
    runtime = ServiceRuntime(
        ServiceRuntimeConfig(
            service_name=SERVICE_NAME,
            config_path=config_path,
            heartbeat_path=heartbeat_path,
        )
    )
    runtime.setup_logging()
    logger = logging.getLogger(SERVICE_NAME)
    config = runtime.load_config()
    runtime.install_signal_handlers()
    telemetry_state: dict[str, Any] = {}
    stream_interval_s = float(config.get("stream_interval_s", 0.2))

    service_task = asyncio.create_task(
        service_loop(config, health_socket, logger, telemetry_state, snapshot_json_path),
        name=f"{SERVICE_NAME}-loop",
    )
    heartbeat_task = asyncio.create_task(runtime.heartbeat_loop(), name=f"{SERVICE_NAME}-heartbeat")
    tasks = [service_task, heartbeat_task]

    if HAS_PROTO_GRPC:
        grpc_task = asyncio.create_task(
            grpc_server_loop(
                socket_path=grpc_socket,
                logger=logger,
                telemetry_state=telemetry_state,
                stream_interval_s=stream_interval_s,
            ),
            name=f"{SERVICE_NAME}-grpc",
        )
        tasks.append(grpc_task)
    else:
        logger.warning(GRPC_UNAVAILABLE_MSG)

    await runtime.wait_for_stop()

    for task in tasks:
        task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await asyncio.gather(*tasks, return_exceptions=True)
    logger.info("shutdown complete")
    return 0


def main() -> int:
    return asyncio.run(async_main())


if __name__ == "__main__":
    raise SystemExit(main())
