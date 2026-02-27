from __future__ import annotations

from services.telemetryd.main import build_snapshot
from services.telemetryd.sources import SensorFrame


def test_build_snapshot_maps_gps_and_imu_fields() -> None:
    frames = [
        SensorFrame(
            source="simulated_gps",
            timestamp_ms=1000,
            values={
                "vehicle_speed_mps": 12.5,
                "gps_speed_mps": 12.3,
                "lat": 34.0,
                "lon": -118.0,
            },
            confidence={"vehicle_speed_mps": 0.8, "gps_speed_mps": 0.9, "lat": 0.95, "lon": 0.95},
        ),
        SensorFrame(
            source="simulated_imu",
            timestamp_ms=1100,
            values={
                "accel_mps2_x": 0.3,
                "accel_mps2_y": 0.2,
                "accel_mps2_z": 9.8,
                "gyro_rps_x": 0.01,
                "gyro_rps_y": 0.02,
                "gyro_rps_z": 0.03,
            },
            confidence={"accel_mps2_x": 0.7, "gyro_rps_z": 0.6},
        ),
        SensorFrame(
            source="simulated_analog_frontend",
            timestamp_ms=1090,
            values={
                "engine_rpm": 2400.0,
                "coolant_temp_c": 86.5,
                "battery_voltage_v": 13.8,
                "fuel_level_pct": 47.2,
            },
            confidence={
                "engine_rpm": 0.8,
                "coolant_temp_c": 0.75,
                "battery_voltage_v": 0.78,
                "fuel_level_pct": 0.65,
            },
        ),
    ]
    trip_state = {"active": True, "distance_m": 42.0, "duration_s": 12.0}

    snapshot = build_snapshot(frames, trip_state=trip_state)

    assert snapshot.timestamp_ms == 1100
    assert snapshot.vehicle_speed_mps.value == 12.5
    assert snapshot.gps_speed_mps.value == 12.3
    assert snapshot.lat == 34.0
    assert snapshot.lon == -118.0
    assert snapshot.accel_mps2_z.value == 9.8
    assert snapshot.engine_rpm.value == 2400.0
    assert snapshot.coolant_temp_c.value == 86.5
    assert snapshot.battery_voltage_v.value == 13.8
    assert snapshot.fuel_level_pct.value == 47.2
    assert snapshot.trip_distance_m.value == 42.0
    assert snapshot.trip_duration_s.value == 12.0


def test_build_snapshot_prefers_obd_speed_and_rpm() -> None:
    frames = [
        SensorFrame(
            source="simulated_gps",
            timestamp_ms=1000,
            values={"vehicle_speed_mps": 10.0, "gps_speed_mps": 10.0},
            confidence={"vehicle_speed_mps": 0.72, "gps_speed_mps": 0.9},
        ),
        SensorFrame(
            source="simulated_analog_frontend",
            timestamp_ms=1010,
            values={"engine_rpm": 1800.0},
            confidence={"engine_rpm": 0.78},
        ),
        SensorFrame(
            source="simulated_obd",
            timestamp_ms=1020,
            values={"vehicle_speed_mps": 12.4, "engine_rpm": 2200.0},
            confidence={"vehicle_speed_mps": 0.95, "engine_rpm": 0.96},
        ),
    ]
    snapshot = build_snapshot(
        frames,
        trip_state={"active": False, "distance_m": 0.0, "duration_s": 0.0},
    )
    assert snapshot.vehicle_speed_mps.value == 12.4
    assert snapshot.engine_rpm.value == 2200.0


def test_build_snapshot_ignores_low_confidence_obd_override() -> None:
    frames = [
        SensorFrame(
            source="simulated_gps",
            timestamp_ms=1000,
            values={"vehicle_speed_mps": 11.0},
            confidence={"vehicle_speed_mps": 0.92},
        ),
        SensorFrame(
            source="simulated_obd",
            timestamp_ms=1010,
            values={"vehicle_speed_mps": 16.0},
            confidence={"vehicle_speed_mps": 0.55},
        ),
    ]
    snapshot = build_snapshot(
        frames,
        trip_state={"active": False, "distance_m": 0.0, "duration_s": 0.0},
    )
    assert snapshot.vehicle_speed_mps.value == 11.0
