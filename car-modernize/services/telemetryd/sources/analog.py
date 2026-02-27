from __future__ import annotations

import asyncio
import json
import math
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .base import SensorFrame


@dataclass(frozen=True)
class AnalogCalibrationProfile:
    rpm_scale: float = 1.0
    rpm_offset: float = 0.0
    coolant_scale: float = 1.0
    coolant_offset_c: float = 0.0
    fuel_scale: float = 1.0
    fuel_offset_pct: float = 0.0
    battery_scale: float = 1.0
    battery_offset_v: float = 0.0
    rpm_points: tuple[tuple[float, float], ...] = ()
    coolant_points: tuple[tuple[float, float], ...] = ()
    fuel_points: tuple[tuple[float, float], ...] = ()
    battery_points: tuple[tuple[float, float], ...] = ()

    @classmethod
    def from_mapping(cls, payload: dict[str, Any]) -> AnalogCalibrationProfile:
        def _read(name: str, default: float) -> float:
            value = payload.get(name, default)
            try:
                return float(value)
            except (TypeError, ValueError):
                return float(default)

        def _read_points(name: str) -> tuple[tuple[float, float], ...]:
            raw = payload.get(name, [])
            if not isinstance(raw, list):
                return ()
            points: list[tuple[float, float]] = []
            for item in raw:
                if not isinstance(item, (list, tuple)):
                    continue
                if len(item) != 2:
                    continue
                try:
                    raw_value = float(item[0])
                    calibrated_value = float(item[1])
                except (TypeError, ValueError):
                    continue
                points.append((raw_value, calibrated_value))
            points.sort(key=lambda pair: pair[0])
            return tuple(points)

        return cls(
            rpm_scale=_read("rpm_scale", 1.0),
            rpm_offset=_read("rpm_offset", 0.0),
            coolant_scale=_read("coolant_scale", 1.0),
            coolant_offset_c=_read("coolant_offset_c", 0.0),
            fuel_scale=_read("fuel_scale", 1.0),
            fuel_offset_pct=_read("fuel_offset_pct", 0.0),
            battery_scale=_read("battery_scale", 1.0),
            battery_offset_v=_read("battery_offset_v", 0.0),
            rpm_points=_read_points("rpm_points"),
            coolant_points=_read_points("coolant_points"),
            fuel_points=_read_points("fuel_points"),
            battery_points=_read_points("battery_points"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "rpm_scale": self.rpm_scale,
            "rpm_offset": self.rpm_offset,
            "coolant_scale": self.coolant_scale,
            "coolant_offset_c": self.coolant_offset_c,
            "fuel_scale": self.fuel_scale,
            "fuel_offset_pct": self.fuel_offset_pct,
            "battery_scale": self.battery_scale,
            "battery_offset_v": self.battery_offset_v,
            "rpm_points": [[x, y] for x, y in self.rpm_points],
            "coolant_points": [[x, y] for x, y in self.coolant_points],
            "fuel_points": [[x, y] for x, y in self.fuel_points],
            "battery_points": [[x, y] for x, y in self.battery_points],
        }

    def apply_rpm(self, raw: float) -> float:
        return _apply_profile(raw, self.rpm_scale, self.rpm_offset, self.rpm_points)

    def apply_coolant(self, raw: float) -> float:
        return _apply_profile(raw, self.coolant_scale, self.coolant_offset_c, self.coolant_points)

    def apply_fuel(self, raw: float) -> float:
        return _apply_profile(raw, self.fuel_scale, self.fuel_offset_pct, self.fuel_points)

    def apply_battery(self, raw: float) -> float:
        return _apply_profile(raw, self.battery_scale, self.battery_offset_v, self.battery_points)


def _clamp(value: float, min_value: float, max_value: float) -> float:
    return max(min_value, min(max_value, value))


def _interpolate_points(raw: float, points: tuple[tuple[float, float], ...]) -> float:
    if not points:
        return raw
    if len(points) == 1:
        return points[0][1]
    if raw <= points[0][0]:
        return points[0][1]
    if raw >= points[-1][0]:
        return points[-1][1]

    for index in range(1, len(points)):
        left_x, left_y = points[index - 1]
        right_x, right_y = points[index]
        if raw > right_x:
            continue
        span = right_x - left_x
        if span <= 0.0:
            return right_y
        ratio = (raw - left_x) / span
        return left_y + (right_y - left_y) * ratio
    return points[-1][1]


def _apply_profile(
    raw: float,
    scale: float,
    offset: float,
    points: tuple[tuple[float, float], ...],
) -> float:
    if points:
        return _interpolate_points(raw, points)
    return raw * scale + offset


def load_analog_calibration(path: Path | None) -> AnalogCalibrationProfile:
    if path is None:
        return AnalogCalibrationProfile()
    if not path.exists():
        return AnalogCalibrationProfile()

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return AnalogCalibrationProfile()
    if not isinstance(payload, dict):
        return AnalogCalibrationProfile()
    return AnalogCalibrationProfile.from_mapping(payload)


def save_analog_calibration(path: Path, profile: AnalogCalibrationProfile) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(profile.to_dict(), indent=2), encoding="utf-8")
    tmp_path.replace(path)


class SimulatedAnalogFrontendSource:
    name = "simulated_analog_frontend"

    def __init__(
        self,
        *,
        interval_s: float = 0.2,
        calibration: AnalogCalibrationProfile | None = None,
    ) -> None:
        self._interval_s = interval_s
        self._running = False
        self._tick = 0
        self._calibration = calibration or AnalogCalibrationProfile()

    async def probe(self) -> bool:
        return True

    async def start(self) -> None:
        self._running = True

    async def stop(self) -> None:
        self._running = False

    async def read(self) -> SensorFrame:
        if not self._running:
            raise RuntimeError("simulated_analog_frontend source is not started")

        await asyncio.sleep(self._interval_s)
        self._tick += 1

        raw_rpm = 950.0 + 2200.0 * (0.5 + 0.5 * math.sin(self._tick / 7.0))
        raw_coolant = 79.0 + 12.0 * (0.5 + 0.5 * math.sin(self._tick / 21.0))
        raw_fuel = 58.0 + 2.0 * math.sin(self._tick / 120.0) - 0.01 * self._tick
        raw_battery = 13.6 + 0.25 * math.sin(self._tick / 24.0)

        rpm = self._calibration.apply_rpm(raw_rpm)
        coolant = self._calibration.apply_coolant(raw_coolant)
        fuel = self._calibration.apply_fuel(raw_fuel)
        battery = self._calibration.apply_battery(raw_battery)

        clamped_rpm = _clamp(rpm, 0.0, 9000.0)
        clamped_coolant = _clamp(coolant, -40.0, 150.0)
        clamped_fuel = _clamp(fuel, 0.0, 100.0)
        clamped_battery = _clamp(battery, 9.0, 16.5)

        rpm_confidence = 0.86 if clamped_rpm == rpm else 0.45
        coolant_confidence = 0.82 if clamped_coolant == coolant else 0.4
        fuel_confidence = 0.7 if clamped_fuel == fuel else 0.35
        battery_confidence = 0.8 if clamped_battery == battery else 0.4

        return SensorFrame(
            source=self.name,
            timestamp_ms=int(time.time() * 1000),
            values={
                "engine_rpm": clamped_rpm,
                "coolant_temp_c": clamped_coolant,
                "fuel_level_pct": clamped_fuel,
                "battery_voltage_v": clamped_battery,
            },
            confidence={
                "engine_rpm": rpm_confidence,
                "coolant_temp_c": coolant_confidence,
                "fuel_level_pct": fuel_confidence,
                "battery_voltage_v": battery_confidence,
            },
        )

    async def health(self) -> str:
        return "ok" if self._running else "stopped"
