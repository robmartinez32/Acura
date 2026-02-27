from __future__ import annotations

import asyncio
import math
import time

from .base import SensorFrame


class SimulatedGpsSource:
    name = "simulated_gps"

    def __init__(self, interval_s: float = 0.5) -> None:
        self._interval_s = interval_s
        self._running = False
        self._tick = 0

    async def probe(self) -> bool:
        return True

    async def start(self) -> None:
        self._running = True

    async def stop(self) -> None:
        self._running = False

    async def read(self) -> SensorFrame:
        if not self._running:
            raise RuntimeError("simulated_gps source is not started")

        await asyncio.sleep(self._interval_s)
        self._tick += 1

        speed_mps = max(0.0, 14.0 + 8.0 * math.sin(self._tick / 10))
        lat = 34.0522 + 0.00015 * math.sin(self._tick / 14)
        lon = -118.2437 + 0.00015 * math.cos(self._tick / 14)

        return SensorFrame(
            source=self.name,
            timestamp_ms=int(time.time() * 1000),
            values={
                "vehicle_speed_mps": speed_mps,
                "gps_speed_mps": speed_mps,
                "lat": lat,
                "lon": lon,
            },
            confidence={
                "vehicle_speed_mps": 0.85,
                "gps_speed_mps": 0.9,
                "lat": 0.95,
                "lon": 0.95,
            },
        )

    async def health(self) -> str:
        return "ok" if self._running else "stopped"


class SimulatedImuSource:
    name = "simulated_imu"

    def __init__(self, interval_s: float = 0.1) -> None:
        self._interval_s = interval_s
        self._running = False
        self._tick = 0

    async def probe(self) -> bool:
        return True

    async def start(self) -> None:
        self._running = True

    async def stop(self) -> None:
        self._running = False

    async def read(self) -> SensorFrame:
        if not self._running:
            raise RuntimeError("simulated_imu source is not started")

        await asyncio.sleep(self._interval_s)
        self._tick += 1

        ax = 0.8 * math.sin(self._tick / 6)
        ay = 0.6 * math.sin(self._tick / 8)
        az = 9.81 + 0.1 * math.sin(self._tick / 12)

        gx = 0.02 * math.sin(self._tick / 5)
        gy = 0.03 * math.sin(self._tick / 7)
        gz = 0.01 * math.cos(self._tick / 9)

        return SensorFrame(
            source=self.name,
            timestamp_ms=int(time.time() * 1000),
            values={
                "accel_mps2_x": ax,
                "accel_mps2_y": ay,
                "accel_mps2_z": az,
                "gyro_rps_x": gx,
                "gyro_rps_y": gy,
                "gyro_rps_z": gz,
            },
            confidence={
                "accel_mps2_x": 0.85,
                "accel_mps2_y": 0.85,
                "accel_mps2_z": 0.85,
                "gyro_rps_x": 0.8,
                "gyro_rps_y": 0.8,
                "gyro_rps_z": 0.8,
            },
        )

    async def health(self) -> str:
        return "ok" if self._running else "stopped"
