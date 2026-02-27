from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from services.telemetryd.main import build_source_manager
from services.telemetryd.sources import (
    AnalogCalibrationProfile,
    SensorFrame,
    SimulatedAnalogFrontendSource,
    SimulatedGpsSource,
    SimulatedImuSource,
    SimulatedObdSource,
    SourceManager,
    load_analog_calibration,
    save_analog_calibration,
)


def test_simulated_sources_emit_expected_fields() -> None:
    async def _run() -> None:
        gps = SimulatedGpsSource(interval_s=0.0)
        imu = SimulatedImuSource(interval_s=0.0)

        assert await gps.probe()
        assert await imu.probe()

        await gps.start()
        await imu.start()

        gps_frame = await gps.read()
        imu_frame = await imu.read()

        assert gps_frame.source == "simulated_gps"
        assert "vehicle_speed_mps" in gps_frame.values
        assert "lat" in gps_frame.values
        assert "lon" in gps_frame.values

        assert imu_frame.source == "simulated_imu"
        assert "accel_mps2_x" in imu_frame.values
        assert "gyro_rps_z" in imu_frame.values

        await gps.stop()
        await imu.stop()

    asyncio.run(_run())


def test_source_manager_starts_and_collects() -> None:
    async def _run() -> None:
        manager = SourceManager(
            [
                SimulatedGpsSource(interval_s=0.0),
                SimulatedImuSource(interval_s=0.0),
            ]
        )

        await manager.start()
        frames = await manager.collect_once()
        summary = await manager.health_summary()

        assert len(frames) == 2
        assert set(summary.keys()) == {"simulated_gps", "simulated_imu"}
        assert all(status == "ok" for status in summary.values())

        await manager.stop()
        stopped_summary = await manager.health_summary()
        assert all(status == "stopped" for status in stopped_summary.values())

    asyncio.run(_run())


def test_source_manager_collects_diagnostics_summary() -> None:
    class DiagnosticsSource:
        name = "diagnostics_source"

        async def probe(self) -> bool:
            return True

        async def start(self) -> None:
            return None

        async def stop(self) -> None:
            return None

        async def read(self) -> SensorFrame:
            return SensorFrame(
                source=self.name,
                timestamp_ms=1000,
                values={"vehicle_speed_mps": 0.0},
                confidence={"vehicle_speed_mps": 1.0},
            )

        async def health(self) -> str:
            return "ok"

        def diagnostics(self) -> dict[str, object]:
            return {"backend": "test", "connected": True}

    async def _run() -> None:
        manager = SourceManager([DiagnosticsSource()])
        await manager.start()
        await manager.collect_once()
        diagnostics = await manager.diagnostics_summary()
        assert diagnostics["diagnostics_source"]["backend"] == "test"
        assert diagnostics["diagnostics_source"]["connected"] is True
        await manager.stop()

    asyncio.run(_run())


def test_build_source_manager_defaults_to_simulated_sources() -> None:
    manager = build_source_manager(config={}, logger=logging.getLogger("test"))
    assert isinstance(manager, SourceManager)


def test_simulated_analog_source_emits_expected_fields() -> None:
    async def _run() -> None:
        analog = SimulatedAnalogFrontendSource(interval_s=0.0)
        assert await analog.probe()
        await analog.start()
        frame = await analog.read()
        assert frame.source == "simulated_analog_frontend"
        assert "engine_rpm" in frame.values
        assert "coolant_temp_c" in frame.values
        assert "fuel_level_pct" in frame.values
        assert "battery_voltage_v" in frame.values
        await analog.stop()

    asyncio.run(_run())


def test_simulated_obd_source_emits_expected_fields() -> None:
    async def _run() -> None:
        obd = SimulatedObdSource(interval_s=0.0)
        assert await obd.probe()
        await obd.start()
        frame = await obd.read()
        assert frame.source == "simulated_obd"
        assert "vehicle_speed_mps" in frame.values
        assert "engine_rpm" in frame.values
        assert "coolant_temp_c" in frame.values
        assert "battery_voltage_v" in frame.values
        await obd.stop()

    asyncio.run(_run())


def test_build_source_manager_adds_analog_source_when_enabled() -> None:
    manager = build_source_manager(
        config={
            "enable_simulated_sources": False,
            "enable_simulated_analog_frontend": True,
            "simulated_analog_interval_s": 0.0,
        },
        logger=logging.getLogger("test"),
    )
    assert isinstance(manager, SourceManager)


def test_build_source_manager_adds_obd_source_when_enabled() -> None:
    manager = build_source_manager(
        config={
            "enable_simulated_sources": False,
            "enable_simulated_obd_source": True,
            "simulated_obd_interval_s": 0.0,
        },
        logger=logging.getLogger("test"),
    )
    assert isinstance(manager, SourceManager)


def test_build_source_manager_supports_obd_backend_simulated() -> None:
    manager = build_source_manager(
        config={
            "enable_simulated_sources": False,
            "obd_backend": "simulated",
            "obd_interval_s": 0.0,
        },
        logger=logging.getLogger("test"),
    )
    assert isinstance(manager, SourceManager)


def test_load_analog_calibration_handles_missing_file(tmp_path: Path) -> None:
    profile = load_analog_calibration(tmp_path / "missing-calibration.json")
    assert profile.rpm_scale == 1.0


def test_load_analog_calibration_reads_values(tmp_path: Path) -> None:
    calibration_path = tmp_path / "analog-calibration.json"
    calibration_path.write_text(
        '{"rpm_scale":1.1,"coolant_offset_c":2.5,"fuel_offset_pct":-3.0}',
        encoding="utf-8",
    )
    profile = load_analog_calibration(calibration_path)
    assert profile.rpm_scale == 1.1
    assert profile.coolant_offset_c == 2.5
    assert profile.fuel_offset_pct == -3.0


def test_load_analog_calibration_reads_points(tmp_path: Path) -> None:
    calibration_path = tmp_path / "analog-calibration-points.json"
    calibration_path.write_text(
        '{"fuel_points":[[0,0],[100,20],[200,50]]}',
        encoding="utf-8",
    )
    profile = load_analog_calibration(calibration_path)
    assert profile.fuel_points == ((0.0, 0.0), (100.0, 20.0), (200.0, 50.0))


def test_save_analog_calibration_round_trip(tmp_path: Path) -> None:
    target = tmp_path / "analog-save.json"
    profile = AnalogCalibrationProfile(
        rpm_scale=1.03,
        fuel_points=((0.0, 0.0), (1023.0, 100.0)),
    )
    save_analog_calibration(target, profile)
    loaded = load_analog_calibration(target)
    assert loaded.rpm_scale == 1.03
    assert loaded.fuel_points == ((0.0, 0.0), (1023.0, 100.0))
