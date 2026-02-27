from __future__ import annotations

import asyncio
import time
from pathlib import Path

import aiosqlite

from services.storaged.main import (
    CURRENT_SCHEMA_VERSION,
    apply_retention,
    build_storage_snapshot,
    init_db,
)


def test_apply_retention_removes_old_rows(tmp_path: Path) -> None:
    db_path = tmp_path / "retention.db"
    now_ms = int(time.time() * 1000)

    async def _run() -> None:
        async with aiosqlite.connect(db_path) as db:
            await init_db(db)

            await db.execute(
                """
                INSERT INTO telemetry_samples (
                    ts_ms, speed, gps_speed, lat, lon, ax, ay, az, source_mask, confidence
                ) VALUES (?, 1, 1, 0, 0, 0, 0, 0, 1, 1)
                """,
                (now_ms - 10_000,),
            )
            await db.execute(
                """
                INSERT INTO telemetry_samples (
                    ts_ms, speed, gps_speed, lat, lon, ax, ay, az, source_mask, confidence
                ) VALUES (?, 2, 2, 0, 0, 0, 0, 0, 1, 1)
                """,
                (now_ms,),
            )

            await db.execute(
                """
                INSERT INTO trip_sessions (
                    id, start_ts_ms, end_ts_ms, distance_m,
                    duration_s, active, created_ts_ms, updated_ts_ms
                ) VALUES ('old-trip', ?, ?, 1, 1, 0, ?, ?)
                """,
                (now_ms - 20_000, now_ms - 10_000, now_ms - 20_000, now_ms - 10_000),
            )
            await db.execute(
                """
                INSERT INTO trip_sessions (
                    id, start_ts_ms, end_ts_ms, distance_m,
                    duration_s, active, created_ts_ms, updated_ts_ms
                ) VALUES ('active-trip', ?, NULL, 1, 1, 1, ?, ?)
                """,
                (now_ms - 5_000, now_ms - 5_000, now_ms),
            )

            await db.execute(
                """
                INSERT INTO alert_events (ts_ms, severity, code, message)
                VALUES (?, 2, 'OLD', 'old')
                """,
                (now_ms - 30_000,),
            )
            await db.execute(
                """
                INSERT INTO alert_events (ts_ms, severity, code, message)
                VALUES (?, 2, 'NEW', 'new')
                """,
                (now_ms,),
            )
            await db.commit()

        deleted_samples, deleted_trips, deleted_alerts = await apply_retention(
            db_path=db_path,
            telemetry_cutoff_ms=now_ms - 1_000,
            trip_cutoff_ms=now_ms - 1_000,
            alert_cutoff_ms=now_ms - 1_000,
        )

        assert deleted_samples == 1
        assert deleted_trips == 1
        assert deleted_alerts == 1

        async with aiosqlite.connect(db_path) as db:
            cur = await db.execute("SELECT COUNT(*) FROM telemetry_samples")
            telemetry_remaining = int((await cur.fetchone())[0])
            cur = await db.execute("SELECT COUNT(*) FROM trip_sessions")
            trips_remaining = int((await cur.fetchone())[0])
            cur = await db.execute("SELECT COUNT(*) FROM alert_events")
            alerts_remaining = int((await cur.fetchone())[0])

        assert telemetry_remaining == 1
        assert trips_remaining == 1
        assert alerts_remaining == 1

    asyncio.run(_run())


def test_init_db_sets_schema_version_and_snapshot_metadata(tmp_path: Path) -> None:
    db_path = tmp_path / "schema.db"

    async def _run() -> None:
        async with aiosqlite.connect(db_path) as db:
            schema_version = await init_db(db)
            assert schema_version == CURRENT_SCHEMA_VERSION

            cur = await db.execute("PRAGMA user_version;")
            row = await cur.fetchone()
            assert row is not None
            assert int(row[0]) == CURRENT_SCHEMA_VERSION

        snapshot = await build_storage_snapshot(
            db_path=db_path,
            retention_policy={
                "telemetry_retention_s": 604800,
                "trip_retention_s": 7776000,
                "alert_retention_s": 2592000,
            },
        )

        assert int(snapshot["schema_version"]) == CURRENT_SCHEMA_VERSION
        policy = snapshot["retention_policy"]
        assert isinstance(policy, dict)
        assert int(policy["telemetry_retention_s"]) == 604800

    asyncio.run(_run())
