from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import sqlite3
import time
import uuid
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import aiosqlite
from common_py import (
    DEFAULT_HEALTH_SOCKET,
    HAS_GRPC,
    ServiceRuntime,
    ServiceRuntimeConfig,
    query_diagd_health,
)

SERVICE_NAME = "storaged"
DEFAULT_GRPC_SOCKET = Path("/run/retrocar/storaged.grpc.sock")
DEFAULT_TELEMETRY_SOCKET = Path("/run/retrocar/telemetryd.grpc.sock")
DEFAULT_DB_PATH = Path("/var/lib/retrocar/storaged/telemetry.db")
DEFAULT_STORAGE_SNAPSHOT_JSON = Path("/run/retrocar/storage_snapshot.json")
CURRENT_SCHEMA_VERSION = 1
GRPC_UNAVAILABLE_MSG = (
    "gRPC modules unavailable; storage ingestion and health servers remain unavailable "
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


def snapshot_to_row(
    snapshot: Any,
) -> tuple[int, float, float, float, float, float, float, float, int, float]:
    source_mask = 0
    for source in snapshot.sources_active:
        source_mask |= 1 << int(source)

    return (
        int(snapshot.timestamp_ms),
        float(snapshot.vehicle_speed_mps.value),
        float(snapshot.gps_speed_mps.value),
        float(snapshot.lat),
        float(snapshot.lon),
        float(snapshot.accel_mps2_x.value),
        float(snapshot.accel_mps2_y.value),
        float(snapshot.accel_mps2_z.value),
        source_mask,
        float(snapshot.vehicle_speed_mps.confidence),
    )


async def get_schema_version(db: aiosqlite.Connection) -> int:
    cur = await db.execute("PRAGMA user_version;")
    row = await cur.fetchone()
    return int(row[0]) if row is not None else 0


async def apply_schema_v1(db: aiosqlite.Connection) -> None:
    await db.execute("PRAGMA journal_mode=WAL;")
    await db.execute("PRAGMA synchronous=NORMAL;")
    await db.execute("PRAGMA busy_timeout=2000;")
    await db.execute(
        """
        CREATE TABLE IF NOT EXISTS telemetry_samples (
            ts_ms INTEGER PRIMARY KEY,
            speed REAL,
            gps_speed REAL,
            lat REAL,
            lon REAL,
            ax REAL,
            ay REAL,
            az REAL,
            source_mask INTEGER,
            confidence REAL
        )
        """
    )
    await db.execute(
        "CREATE INDEX IF NOT EXISTS idx_telemetry_samples_speed ON telemetry_samples(speed)"
    )
    await db.execute(
        """
        CREATE TABLE IF NOT EXISTS trip_sessions (
            id TEXT PRIMARY KEY,
            start_ts_ms INTEGER NOT NULL,
            end_ts_ms INTEGER,
            distance_m REAL NOT NULL DEFAULT 0,
            duration_s REAL NOT NULL DEFAULT 0,
            active INTEGER NOT NULL DEFAULT 1,
            created_ts_ms INTEGER NOT NULL,
            updated_ts_ms INTEGER NOT NULL
        )
        """
    )
    await db.execute(
        "CREATE INDEX IF NOT EXISTS idx_trip_sessions_active ON trip_sessions(active)"
    )
    await db.execute(
        """
        CREATE TABLE IF NOT EXISTS alert_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts_ms INTEGER NOT NULL,
            severity INTEGER NOT NULL,
            code TEXT NOT NULL,
            message TEXT NOT NULL
        )
        """
    )
    await db.execute(
        "CREATE INDEX IF NOT EXISTS idx_alert_events_ts ON alert_events(ts_ms)"
    )
    await db.execute(f"PRAGMA user_version={CURRENT_SCHEMA_VERSION};")
    await db.commit()


async def init_db(db: aiosqlite.Connection) -> int:
    await db.execute("PRAGMA journal_mode=WAL;")
    await db.execute("PRAGMA synchronous=NORMAL;")
    await db.execute("PRAGMA busy_timeout=2000;")

    schema_version = await get_schema_version(db)
    if schema_version == 0:
        await apply_schema_v1(db)
        schema_version = CURRENT_SCHEMA_VERSION
    elif schema_version == CURRENT_SCHEMA_VERSION:
        # Re-run baseline DDL idempotently to keep indices/tables intact on migrated DBs.
        await apply_schema_v1(db)
    elif schema_version > CURRENT_SCHEMA_VERSION:
        raise RuntimeError(
            f"database schema version {schema_version} is newer than supported "
            f"{CURRENT_SCHEMA_VERSION}"
        )
    return schema_version


async def flush_batch(
    db: aiosqlite.Connection,
    batch: list[tuple[int, float, float, float, float, float, float, float, int, float]],
) -> None:
    if not batch:
        return
    await db.executemany(
        """
        INSERT OR REPLACE INTO telemetry_samples (
            ts_ms, speed, gps_speed, lat, lon, ax, ay, az, source_mask, confidence
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        batch,
    )
    await db.commit()


async def flush_alert_batch(
    db: aiosqlite.Connection,
    batch: list[tuple[int, int, str, str]],
) -> None:
    if not batch:
        return
    await db.executemany(
        """
        INSERT INTO alert_events (ts_ms, severity, code, message)
        VALUES (?, ?, ?, ?)
        """,
        batch,
    )
    await db.commit()


def alert_to_row(alert: Any) -> tuple[int, int, str, str]:
    return (
        int(alert.timestamp_ms),
        int(alert.severity),
        str(alert.code),
        str(alert.message),
    )


async def get_active_trip(db_path: Path) -> tuple[str, int, float, float] | None:
    async with aiosqlite.connect(db_path) as db:
        cursor = await db.execute(
            """
            SELECT id, start_ts_ms, distance_m, duration_s
            FROM trip_sessions
            WHERE active = 1
            ORDER BY start_ts_ms DESC
            LIMIT 1
            """
        )
        row = await cursor.fetchone()
        await cursor.close()
        if row is None:
            return None
        return str(row[0]), int(row[1]), float(row[2]), float(row[3])


def trip_tuple_to_message(
    trip_id: str,
    start_ts_ms: int,
    end_ts_ms: int | None,
    distance_m: float,
    duration_s: float,
) -> Any:
    return vehicle_pb2.TripSession(
        id=trip_id,
        start_ts_ms=start_ts_ms,
        end_ts_ms=0 if end_ts_ms is None else end_ts_ms,
        distance_m=distance_m,
        duration_s=duration_s,
    )


async def probe_loop(
    config: Mapping[str, Any],
    health_socket: Path,
    logger: logging.Logger,
    storage_state: dict[str, Any],
) -> None:
    interval = float(config.get("tick_interval_s", 2.0))
    timeout_s = float(config.get("diagd_timeout_s", 1.5))
    logger.info("service probe loop started")
    while True:
        ok, detail = await query_diagd_health(health_socket, timeout_s, logger)
        storage_state["diagd_health_ok"] = ok
        storage_state["diagd_detail"] = detail
        storage_state["last_probe_ts_ms"] = int(time.time() * 1000)
        await asyncio.sleep(interval)


async def ingest_loop(
    config: Mapping[str, Any],
    telemetry_socket: Path,
    db_path: Path,
    logger: logging.Logger,
    storage_state: dict[str, Any],
) -> None:
    if not HAS_PROTO_GRPC:
        while True:
            await asyncio.sleep(2.0)

    batch_size = int(config.get("ingest_batch_size", 25))
    flush_interval_s = float(config.get("ingest_flush_interval_s", 1.0))
    reconnect_delay_s = float(config.get("stream_reconnect_delay_s", 1.0))

    db_path.parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(db_path) as db:
        storage_state["db_path"] = str(db_path)

        while True:
            batch: list[
                tuple[int, float, float, float, float, float, float, float, int, float]
            ] = []
            last_flush_s = time.monotonic()
            storage_state["telemetry_stream"] = "connecting"

            channel = grpc.aio.insecure_channel(f"unix://{telemetry_socket}")
            stub = vehicle_pb2_grpc.TelemetryServiceStub(channel)
            try:
                storage_state["telemetry_stream"] = "connected"
                stream = stub.StreamSnapshots(vehicle_pb2.Empty())
                async for snapshot in stream:
                    batch.append(snapshot_to_row(snapshot))
                    storage_state["last_snapshot_ts_ms"] = int(snapshot.timestamp_ms)
                    storage_state["rows_received"] = int(storage_state.get("rows_received", 0)) + 1
                    storage_state["latest_trip_distance_m"] = float(snapshot.trip_distance_m.value)
                    storage_state["latest_trip_duration_s"] = float(snapshot.trip_duration_s.value)
                    storage_state["latest_trip_active_hint"] = (
                        int(snapshot.lap_timer_state) == int(vehicle_pb2.LAP_TIMER_STATE_RUNNING)
                    )

                    now_s = time.monotonic()
                    should_flush = (
                        len(batch) >= batch_size or now_s - last_flush_s >= flush_interval_s
                    )
                    if should_flush:
                        pending_rows = len(batch)
                        await flush_batch(db, batch)
                        storage_state["rows_written"] = int(
                            storage_state.get("rows_written", 0)
                        ) + pending_rows
                        storage_state["last_flush_ts_ms"] = int(time.time() * 1000)
                        batch.clear()
                        last_flush_s = now_s
            except grpc.aio.AioRpcError as exc:
                storage_state["telemetry_stream"] = f"reconnecting:{exc.code().name}"
                logger.warning("telemetry stream disconnected: %s", exc.code().name)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # pragma: no cover - defensive guard for runtime diagnostics
                storage_state["telemetry_stream"] = "error"
                logger.exception("unexpected ingest loop error: %s", exc)
            finally:
                if batch:
                    pending_rows = len(batch)
                    await flush_batch(db, batch)
                    storage_state["rows_written"] = (
                        int(storage_state.get("rows_written", 0)) + pending_rows
                    )
                    storage_state["last_flush_ts_ms"] = int(time.time() * 1000)
                await channel.close()

            await asyncio.sleep(reconnect_delay_s)


async def alert_ingest_loop(
    config: Mapping[str, Any],
    telemetry_socket: Path,
    db_path: Path,
    logger: logging.Logger,
    storage_state: dict[str, Any],
) -> None:
    if not HAS_PROTO_GRPC:
        while True:
            await asyncio.sleep(2.0)

    batch_size = int(config.get("alert_batch_size", 20))
    flush_interval_s = float(config.get("alert_flush_interval_s", 1.0))
    reconnect_delay_s = float(config.get("stream_reconnect_delay_s", 1.0))

    db_path.parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(db_path) as db:
        while True:
            batch: list[tuple[int, int, str, str]] = []
            last_flush_s = time.monotonic()
            storage_state["alert_stream"] = "connecting"

            channel = grpc.aio.insecure_channel(f"unix://{telemetry_socket}")
            stub = vehicle_pb2_grpc.TelemetryServiceStub(channel)
            try:
                storage_state["alert_stream"] = "connected"
                stream = stub.StreamAlerts(vehicle_pb2.Empty())
                async for alert in stream:
                    batch.append(alert_to_row(alert))
                    storage_state["alerts_received"] = int(
                        storage_state.get("alerts_received", 0)
                    ) + 1
                    storage_state["last_alert_ts_ms"] = int(alert.timestamp_ms)
                    storage_state["last_alert_code"] = str(alert.code)

                    now_s = time.monotonic()
                    should_flush = (
                        len(batch) >= batch_size or now_s - last_flush_s >= flush_interval_s
                    )
                    if should_flush:
                        pending_alerts = len(batch)
                        await flush_alert_batch(db, batch)
                        storage_state["alerts_written"] = int(
                            storage_state.get("alerts_written", 0)
                        ) + pending_alerts
                        storage_state["last_alert_flush_ts_ms"] = int(time.time() * 1000)
                        batch.clear()
                        last_flush_s = now_s
            except grpc.aio.AioRpcError as exc:
                storage_state["alert_stream"] = f"reconnecting:{exc.code().name}"
                logger.warning("alert stream disconnected: %s", exc.code().name)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # pragma: no cover
                storage_state["alert_stream"] = "error"
                logger.exception("unexpected alert ingest error: %s", exc)
            finally:
                if batch:
                    pending_alerts = len(batch)
                    await flush_alert_batch(db, batch)
                    storage_state["alerts_written"] = int(
                        storage_state.get("alerts_written", 0)
                    ) + pending_alerts
                    storage_state["last_alert_flush_ts_ms"] = int(time.time() * 1000)
                await channel.close()

            await asyncio.sleep(reconnect_delay_s)


async def retention_loop(
    config: Mapping[str, Any],
    db_path: Path,
    logger: logging.Logger,
    storage_state: dict[str, Any],
) -> None:
    interval_s = float(config.get("retention_interval_s", 60.0))
    telemetry_retention_s = int(config.get("telemetry_retention_s", 7 * 24 * 3600))
    trip_retention_s = int(config.get("trip_retention_s", 90 * 24 * 3600))
    alert_retention_s = int(config.get("alert_retention_s", 30 * 24 * 3600))
    storage_state["retention_policy"] = {
        "telemetry_retention_s": telemetry_retention_s,
        "trip_retention_s": trip_retention_s,
        "alert_retention_s": alert_retention_s,
        "interval_s": interval_s,
    }

    db_path.parent.mkdir(parents=True, exist_ok=True)

    while True:
        now_ms = int(time.time() * 1000)
        telemetry_cutoff_ms = now_ms - telemetry_retention_s * 1000
        trip_cutoff_ms = now_ms - trip_retention_s * 1000
        alert_cutoff_ms = now_ms - alert_retention_s * 1000

        try:
            telemetry_deleted, trips_deleted, alerts_deleted = await apply_retention(
                db_path=db_path,
                telemetry_cutoff_ms=telemetry_cutoff_ms,
                trip_cutoff_ms=trip_cutoff_ms,
                alert_cutoff_ms=alert_cutoff_ms,
            )

            storage_state["retention_last_run_ts_ms"] = now_ms
            storage_state["retention_deleted_samples"] = telemetry_deleted
            storage_state["retention_deleted_trips"] = trips_deleted
            storage_state["retention_deleted_alerts"] = alerts_deleted
        except Exception as exc:  # pragma: no cover
            logger.exception("retention loop failed: %s", exc)

        await asyncio.sleep(interval_s)


async def apply_retention(
    db_path: Path,
    telemetry_cutoff_ms: int,
    trip_cutoff_ms: int,
    alert_cutoff_ms: int,
) -> tuple[int, int, int]:
    async with aiosqlite.connect(db_path) as db:
        cur = await db.execute(
            "DELETE FROM telemetry_samples WHERE ts_ms < ?",
            (telemetry_cutoff_ms,),
        )
        telemetry_deleted = int(cur.rowcount if cur.rowcount is not None else 0)

        cur = await db.execute(
            """
            DELETE FROM trip_sessions
            WHERE active = 0
              AND COALESCE(end_ts_ms, start_ts_ms) < ?
            """,
            (trip_cutoff_ms,),
        )
        trips_deleted = int(cur.rowcount if cur.rowcount is not None else 0)

        cur = await db.execute(
            "DELETE FROM alert_events WHERE ts_ms < ?",
            (alert_cutoff_ms,),
        )
        alerts_deleted = int(cur.rowcount if cur.rowcount is not None else 0)

        await db.commit()

    return telemetry_deleted, trips_deleted, alerts_deleted


async def initialize_database(
    db_path: Path,
    logger: logging.Logger,
    attempts: int = 10,
    retry_delay_s: float = 0.2,
) -> int:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(1, attempts + 1):
        try:
            async with aiosqlite.connect(db_path) as db:
                schema_version = await init_db(db)
            return schema_version
        except sqlite3.OperationalError as exc:
            if attempt >= attempts:
                raise
            logger.warning(
                "database init retry %s/%s after lock: %s",
                attempt,
                attempts,
                exc,
            )
            await asyncio.sleep(retry_delay_s)
    raise RuntimeError("database init failed")


def build_health_details(storage_state: Mapping[str, Any]) -> list[str]:
    return [
        "storaged ingestion + health endpoint online",
        f"diagd_probe_ok={bool(storage_state.get('diagd_health_ok', False))}",
        f"telemetry_stream={storage_state.get('telemetry_stream', 'disconnected')}",
        f"alert_stream={storage_state.get('alert_stream', 'disconnected')}",
        f"rows_received={int(storage_state.get('rows_received', 0))}",
        f"rows_written={int(storage_state.get('rows_written', 0))}",
        f"alerts_received={int(storage_state.get('alerts_received', 0))}",
        f"alerts_written={int(storage_state.get('alerts_written', 0))}",
        f"last_alert_code={storage_state.get('last_alert_code', 'none')}",
        f"last_snapshot_ts_ms={int(storage_state.get('last_snapshot_ts_ms', 0))}",
        f"active_trip_id={storage_state.get('active_trip_id', 'none')}",
        f"completed_trips={int(storage_state.get('completed_trips', 0))}",
        f"latest_trip_distance_m={float(storage_state.get('latest_trip_distance_m', 0.0)):.1f}",
        f"retention_last_run_ts_ms={int(storage_state.get('retention_last_run_ts_ms', 0))}",
        f"retention_deleted_samples={int(storage_state.get('retention_deleted_samples', 0))}",
        f"retention_deleted_trips={int(storage_state.get('retention_deleted_trips', 0))}",
        f"retention_deleted_alerts={int(storage_state.get('retention_deleted_alerts', 0))}",
        f"schema_version={int(storage_state.get('schema_version', 0))}",
        f"storage_snapshot_ts_ms={int(storage_state.get('storage_snapshot_ts_ms', 0))}",
        f"db_path={storage_state.get('db_path', 'unset')}",
    ]


async def build_storage_snapshot(
    db_path: Path,
    recent_alert_limit: int = 5,
    recent_trip_limit: int = 5,
    retention_policy: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    async with aiosqlite.connect(db_path) as db:
        await db.execute("PRAGMA busy_timeout=2000;")

        cur = await db.execute("SELECT COUNT(*) FROM telemetry_samples")
        row = await cur.fetchone()
        telemetry_count = int(row[0]) if row is not None else 0

        cur = await db.execute("SELECT COUNT(*) FROM alert_events")
        row = await cur.fetchone()
        alert_count = int(row[0]) if row is not None else 0

        cur = await db.execute("SELECT COUNT(*) FROM trip_sessions")
        row = await cur.fetchone()
        trip_count = int(row[0]) if row is not None else 0

        cur = await db.execute("SELECT COUNT(*) FROM trip_sessions WHERE active = 1")
        row = await cur.fetchone()
        active_trip_count = int(row[0]) if row is not None else 0

        cur = await db.execute(
            """
            SELECT ts_ms, severity, code, message
            FROM alert_events
            ORDER BY ts_ms DESC
            LIMIT 1
            """
        )
        alert_row = await cur.fetchone()

        cur = await db.execute(
            """
            SELECT id, start_ts_ms, end_ts_ms, distance_m, duration_s, active
            FROM trip_sessions
            ORDER BY start_ts_ms DESC
            LIMIT 1
            """
        )
        trip_row = await cur.fetchone()

        cur = await db.execute(
            """
            SELECT ts_ms, severity, code, message
            FROM alert_events
            ORDER BY ts_ms DESC
            LIMIT ?
            """,
            (max(1, recent_alert_limit),),
        )
        alert_rows = await cur.fetchall()

        cur = await db.execute(
            """
            SELECT id, start_ts_ms, end_ts_ms, distance_m, duration_s, active
            FROM trip_sessions
            ORDER BY start_ts_ms DESC
            LIMIT ?
            """,
            (max(1, recent_trip_limit),),
        )
        trip_rows = await cur.fetchall()

    latest_alert: dict[str, Any] | None = None
    if alert_row is not None:
        latest_alert = {
            "timestamp_ms": int(alert_row[0]),
            "severity": int(alert_row[1]),
            "code": str(alert_row[2]),
            "message": str(alert_row[3]),
        }

    latest_trip: dict[str, Any] | None = None
    if trip_row is not None:
        end_ts_ms = 0 if trip_row[2] is None else int(trip_row[2])
        latest_trip = {
            "id": str(trip_row[0]),
            "start_ts_ms": int(trip_row[1]),
            "end_ts_ms": end_ts_ms,
            "distance_m": float(trip_row[3]),
            "duration_s": float(trip_row[4]),
            "active": bool(int(trip_row[5])),
        }

    recent_alerts: list[dict[str, Any]] = []
    for row in alert_rows:
        recent_alerts.append(
            {
                "timestamp_ms": int(row[0]),
                "severity": int(row[1]),
                "code": str(row[2]),
                "message": str(row[3]),
            }
        )

    recent_trips: list[dict[str, Any]] = []
    for row in trip_rows:
        end_ts_ms = 0 if row[2] is None else int(row[2])
        recent_trips.append(
            {
                "id": str(row[0]),
                "start_ts_ms": int(row[1]),
                "end_ts_ms": end_ts_ms,
                "distance_m": float(row[3]),
                "duration_s": float(row[4]),
                "active": bool(int(row[5])),
            }
        )

    return {
        "timestamp_ms": int(time.time() * 1000),
        "schema_version": CURRENT_SCHEMA_VERSION,
        "retention_policy": dict(retention_policy or {}),
        "counts": {
            "telemetry_samples": telemetry_count,
            "alerts": alert_count,
            "trips": trip_count,
            "active_trips": active_trip_count,
        },
        "latest_alert": latest_alert,
        "latest_trip": latest_trip,
        "recent_alerts": recent_alerts,
        "recent_trips": recent_trips,
    }


def write_storage_snapshot(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    tmp_path.replace(path)


async def storage_snapshot_loop(
    config: Mapping[str, Any],
    db_path: Path,
    snapshot_path: Path,
    logger: logging.Logger,
    storage_state: dict[str, Any],
) -> None:
    interval_s = float(config.get("storage_snapshot_interval_s", 2.0))
    recent_alert_limit = int(config.get("storage_snapshot_recent_alert_limit", 5))
    recent_trip_limit = int(config.get("storage_snapshot_recent_trip_limit", 5))
    while True:
        try:
            retention_policy = storage_state.get("retention_policy")
            payload = await build_storage_snapshot(
                db_path=db_path,
                recent_alert_limit=recent_alert_limit,
                recent_trip_limit=recent_trip_limit,
                retention_policy=(
                    retention_policy if isinstance(retention_policy, Mapping) else None
                ),
            )
            write_storage_snapshot(snapshot_path, payload)
            storage_state["storage_snapshot_ts_ms"] = int(payload["timestamp_ms"])
            latest_alert = payload.get("latest_alert")
            if isinstance(latest_alert, dict):
                storage_state["last_alert_code"] = str(latest_alert.get("code", "none"))
            latest_trip = payload.get("latest_trip")
            if isinstance(latest_trip, dict):
                storage_state["active_trip_id"] = str(latest_trip.get("id", "none"))
        except Exception as exc:  # pragma: no cover
            logger.exception("storage snapshot loop failed: %s", exc)
        await asyncio.sleep(interval_s)


if HAS_PROTO_GRPC:
    class HealthServicer(vehicle_pb2_grpc.HealthServiceServicer):  # type: ignore[misc]
        def __init__(self, storage_state: Mapping[str, Any]) -> None:
            self._storage_state = storage_state
            self._version = os.environ.get("RETROCAR_VERSION", "0.1.0")

        def _report(self) -> Any:
            return vehicle_pb2.HealthReport(
                service_name=SERVICE_NAME,
                status=vehicle_pb2.HEALTH_STATUS_LEVEL_OK,
                version=self._version,
                timestamp_ms=int(time.time() * 1000),
                details=build_health_details(self._storage_state),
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


    class TripServicer(vehicle_pb2_grpc.TripServiceServicer):  # type: ignore[misc]
        def __init__(self, db_path: Path, storage_state: dict[str, Any]) -> None:
            self._db_path = db_path
            self._storage_state = storage_state

        async def StartTrip(self, request: Any, context: Any) -> Any:  # noqa: N802
            del request
            del context

            active_trip = await get_active_trip(self._db_path)
            if active_trip is not None:
                trip_id, start_ts_ms, distance_m, duration_s = active_trip
                self._storage_state["active_trip_id"] = trip_id
                return trip_tuple_to_message(
                    trip_id=trip_id,
                    start_ts_ms=start_ts_ms,
                    end_ts_ms=None,
                    distance_m=distance_m,
                    duration_s=duration_s,
                )

            now_ms = int(time.time() * 1000)
            trip_id = f"trip-{now_ms}-{uuid.uuid4().hex[:6]}"
            async with aiosqlite.connect(self._db_path) as db:
                await db.execute(
                    """
                    INSERT INTO trip_sessions (
                        id, start_ts_ms, end_ts_ms, distance_m,
                        duration_s, active, created_ts_ms, updated_ts_ms
                    ) VALUES (?, ?, NULL, 0, 0, 1, ?, ?)
                    """,
                    (trip_id, now_ms, now_ms, now_ms),
                )
                await db.commit()

            self._storage_state["active_trip_id"] = trip_id
            self._storage_state["latest_trip_distance_m"] = 0.0
            self._storage_state["latest_trip_duration_s"] = 0.0

            return trip_tuple_to_message(
                trip_id=trip_id,
                start_ts_ms=now_ms,
                end_ts_ms=None,
                distance_m=0.0,
                duration_s=0.0,
            )

        async def StopTrip(self, request: Any, context: Any) -> Any:  # noqa: N802
            del request
            del context

            active_trip = await get_active_trip(self._db_path)
            if active_trip is None:
                return vehicle_pb2.TripSession()

            trip_id, start_ts_ms, existing_distance_m, existing_duration_s = active_trip
            now_ms = int(time.time() * 1000)
            latest_distance_m = float(
                self._storage_state.get("latest_trip_distance_m", existing_distance_m)
            )
            duration_s = max(existing_duration_s, (now_ms - start_ts_ms) / 1000.0)

            async with aiosqlite.connect(self._db_path) as db:
                await db.execute(
                    """
                    UPDATE trip_sessions
                    SET end_ts_ms = ?, distance_m = ?, duration_s = ?, active = 0, updated_ts_ms = ?
                    WHERE id = ?
                    """,
                    (now_ms, latest_distance_m, duration_s, now_ms, trip_id),
                )
                await db.commit()

            self._storage_state["active_trip_id"] = "none"
            self._storage_state["completed_trips"] = int(
                self._storage_state.get("completed_trips", 0)
            ) + 1

            return trip_tuple_to_message(
                trip_id=trip_id,
                start_ts_ms=start_ts_ms,
                end_ts_ms=now_ms,
                distance_m=latest_distance_m,
                duration_s=duration_s,
            )

        async def GetTrips(self, request: Any, context: Any) -> Any:  # noqa: N802
            del request
            del context

            trips: list[Any] = []
            async with aiosqlite.connect(self._db_path) as db:
                cursor = await db.execute(
                    """
                    SELECT id, start_ts_ms, end_ts_ms, distance_m, duration_s
                    FROM trip_sessions
                    ORDER BY start_ts_ms DESC
                    LIMIT 50
                    """
                )
                rows = await cursor.fetchall()
                await cursor.close()

            for row in rows:
                trips.append(
                    trip_tuple_to_message(
                        trip_id=str(row[0]),
                        start_ts_ms=int(row[1]),
                        end_ts_ms=(None if row[2] is None else int(row[2])),
                        distance_m=float(row[3]),
                        duration_s=float(row[4]),
                    )
                )

            return vehicle_pb2.TripList(trips=trips)


async def grpc_server_loop(
    socket_path: Path,
    logger: logging.Logger,
    storage_state: dict[str, Any],
    db_path: Path,
) -> None:
    if not HAS_PROTO_GRPC:
        raise RuntimeError("gRPC dependencies unavailable")

    socket_path.parent.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(FileNotFoundError):
        socket_path.unlink()

    server = grpc.aio.server(options=(("grpc.so_reuseport", 0),))
    vehicle_pb2_grpc.add_HealthServiceServicer_to_server(HealthServicer(storage_state), server)
    vehicle_pb2_grpc.add_TripServiceServicer_to_server(
        TripServicer(db_path=db_path, storage_state=storage_state), server
    )

    bound_port = server.add_insecure_port(f"unix://{socket_path}")
    if bound_port == 0:
        raise RuntimeError(f"failed to bind UDS socket: {socket_path}")

    await server.start()
    logger.info("gRPC storage health server started", extra={"socket_path": str(socket_path)})
    try:
        await server.wait_for_termination()
    finally:
        await server.stop(grace=3)
        with contextlib.suppress(FileNotFoundError):
            socket_path.unlink()


def parse_args() -> tuple[Path, Path, Path, Path, Path, Path, Path]:
    parser = ServiceRuntime.build_arg_parser(SERVICE_NAME)
    parser.add_argument(
        "--health-socket",
        type=Path,
        default=DEFAULT_HEALTH_SOCKET,
        help="diagd health UDS path",
    )
    parser.add_argument(
        "--telemetry-socket",
        type=Path,
        default=DEFAULT_TELEMETRY_SOCKET,
        help="telemetryd UDS path for StreamSnapshots",
    )
    parser.add_argument(
        "--grpc-socket",
        type=Path,
        default=DEFAULT_GRPC_SOCKET,
        help="Unix socket path for storaged health service",
    )
    parser.add_argument(
        "--db-path",
        type=Path,
        default=DEFAULT_DB_PATH,
        help="SQLite database path for telemetry storage",
    )
    parser.add_argument(
        "--storage-snapshot-json",
        type=Path,
        default=DEFAULT_STORAGE_SNAPSHOT_JSON,
        help="JSON output path for storage diagnostics snapshot",
    )
    args = parser.parse_args()
    return (
        args.config,
        args.heartbeat_path,
        args.health_socket,
        args.telemetry_socket,
        args.grpc_socket,
        args.db_path,
        args.storage_snapshot_json,
    )


async def async_main() -> int:
    (
        config_path,
        heartbeat_path,
        health_socket,
        telemetry_socket,
        grpc_socket,
        db_path,
        storage_snapshot_json,
    ) = parse_args()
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
    storage_state: dict[str, Any] = {}
    storage_state["retention_policy"] = {
        "telemetry_retention_s": int(config.get("telemetry_retention_s", 7 * 24 * 3600)),
        "trip_retention_s": int(config.get("trip_retention_s", 90 * 24 * 3600)),
        "alert_retention_s": int(config.get("alert_retention_s", 30 * 24 * 3600)),
        "interval_s": float(config.get("retention_interval_s", 60.0)),
    }
    schema_version = await initialize_database(db_path, logger)
    storage_state["db_path"] = str(db_path)
    storage_state["schema_version"] = schema_version

    probe_task = asyncio.create_task(
        probe_loop(config, health_socket, logger, storage_state),
        name=f"{SERVICE_NAME}-probe",
    )
    ingest_task = asyncio.create_task(
        ingest_loop(config, telemetry_socket, db_path, logger, storage_state),
        name=f"{SERVICE_NAME}-ingest",
    )
    alert_ingest_task = asyncio.create_task(
        alert_ingest_loop(config, telemetry_socket, db_path, logger, storage_state),
        name=f"{SERVICE_NAME}-alert-ingest",
    )
    retention_task = asyncio.create_task(
        retention_loop(config, db_path, logger, storage_state),
        name=f"{SERVICE_NAME}-retention",
    )
    snapshot_task = asyncio.create_task(
        storage_snapshot_loop(
            config=config,
            db_path=db_path,
            snapshot_path=storage_snapshot_json,
            logger=logger,
            storage_state=storage_state,
        ),
        name=f"{SERVICE_NAME}-storage-snapshot",
    )
    heartbeat_task = asyncio.create_task(runtime.heartbeat_loop(), name=f"{SERVICE_NAME}-heartbeat")
    tasks = [
        probe_task,
        ingest_task,
        alert_ingest_task,
        retention_task,
        snapshot_task,
        heartbeat_task,
    ]

    if HAS_PROTO_GRPC:
        health_task = asyncio.create_task(
            grpc_server_loop(grpc_socket, logger, storage_state, db_path),
            name=f"{SERVICE_NAME}-grpc-health",
        )
        tasks.append(health_task)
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
