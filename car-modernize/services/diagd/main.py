from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import platform
import shutil
import sys
import tarfile
import tempfile
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from common_py import ServiceRuntime, ServiceRuntimeConfig

SERVICE_NAME = "diagd"
ROOT_DIR = Path(__file__).resolve().parents[2]
GEN_PY_DIR = ROOT_DIR / "gen" / "python"
DEFAULT_GRPC_SOCKET = Path("/run/retrocar/diagd.grpc.sock")
DEFAULT_HEALTH_SNAPSHOT = Path("/run/retrocar/health_snapshot.json")
DEFAULT_TELEMETRY_SNAPSHOT = Path("/run/retrocar/telemetry_snapshot.json")
DEFAULT_STORAGE_SNAPSHOT = Path("/run/retrocar/storage_snapshot.json")
DEFAULT_BUNDLE_DIR = Path("/run/retrocar/diagnostic_bundles")
DEFAULT_BUNDLE_REQUEST = Path("/run/retrocar/diag_bundle_request.json")
DEFAULT_BUNDLE_RESULT = Path("/run/retrocar/diag_bundle_result.json")
DEFAULT_SERVICE_SOCKET_DIR = Path("/run/retrocar")
TRACKED_SERVICES = [
    "diagd",
    "telemetryd",
    "storaged",
    "lightingd",
    "headlightd",
    "voiced",
    "uicore",
]
TOKEN_KEY_HINTS = ("token", "secret", "password", "api_key", "apikey", "auth")
SSID_KEY_HINTS = ("ssid", "bssid")
LOCATION_KEY_HINTS = ("lat", "lon", "latitude", "longitude")

if str(GEN_PY_DIR) not in sys.path:
    sys.path.insert(0, str(GEN_PY_DIR))

try:
    import grpc  # type: ignore[import-untyped]
    import vehicle_pb2  # type: ignore[import-not-found]
    import vehicle_pb2_grpc  # type: ignore[import-not-found]

    HAS_GRPC = True
except ImportError:
    HAS_GRPC = False


async def service_loop(config: Mapping[str, Any], logger: logging.Logger) -> None:
    interval = float(config.get("tick_interval_s", 5.0))
    logger.info("service loop started", extra={"service": SERVICE_NAME})
    while True:
        logger.info("tick", extra={"service": SERVICE_NAME, "interval_s": interval})
        await asyncio.sleep(interval)


def build_health_snapshot(stale_after_ms: int, heartbeat_dir: Path) -> dict[str, Any]:
    now_ms = int(time.time() * 1000)
    services: list[dict[str, Any]] = []
    ok_count = 0
    stale_count = 0
    missing_count = 0

    for service_name in TRACKED_SERVICES:
        heartbeat_file = heartbeat_dir / f"{service_name}.heartbeat"
        entry: dict[str, Any] = {
            "service_name": service_name,
            "status": "missing",
            "details": [],
            "timestamp_ms": now_ms,
        }

        if heartbeat_file.exists():
            mtime_ms = int(heartbeat_file.stat().st_mtime * 1000)
            age_ms = now_ms - mtime_ms
            entry["last_heartbeat_ms"] = mtime_ms
            entry["age_ms"] = age_ms
            if age_ms <= stale_after_ms:
                entry["status"] = "ok"
                ok_count += 1
            else:
                entry["status"] = "stale"
                stale_count += 1
                entry["details"] = [f"heartbeat older than {stale_after_ms}ms"]
        else:
            missing_count += 1
            entry["details"] = ["heartbeat file not found"]

        services.append(entry)

    return {
        "timestamp_ms": now_ms,
        "services": services,
        "summary": {
            "ok": ok_count,
            "stale": stale_count,
            "missing": missing_count,
            "total": len(TRACKED_SERVICES),
        },
    }


def _merge_grpc_service_reports(
    snapshot: dict[str, Any],
    reports: Mapping[str, Mapping[str, Any]],
) -> None:
    services = snapshot.get("services")
    if not isinstance(services, list):
        return

    for entry in services:
        if not isinstance(entry, dict):
            continue
        service_name = str(entry.get("service_name", ""))
        report = reports.get(service_name)
        if report is None:
            continue

        details = [str(item) for item in entry.get("details", []) if str(item)]
        if bool(report.get("ok", False)):
            grpc_details = [
                str(item)
                for item in report.get("details", [])
                if str(item)
            ]
            if details and str(entry.get("status", "")) != "ok":
                entry["details"] = details + grpc_details
            else:
                entry["details"] = grpc_details
            entry["grpc_status"] = "ok"
            entry["grpc_service_name"] = str(report.get("service_name", service_name))
            entry["grpc_status_level"] = int(report.get("status_level", 0))
            entry["grpc_timestamp_ms"] = int(report.get("timestamp_ms", 0))
            entry["grpc_version"] = str(report.get("version", ""))
        else:
            error = str(report.get("error", "grpc_unavailable"))
            details.append(f"grpc_health={error}")
            entry["details"] = details
            entry["grpc_status"] = "error"
            entry["grpc_error"] = error


async def _fetch_service_health_report(
    service_name: str,
    socket_path: Path,
    timeout_s: float,
) -> tuple[str, dict[str, Any]]:
    if not HAS_GRPC:
        return service_name, {"ok": False, "error": "grpc_unavailable"}
    if not socket_path.exists():
        return service_name, {"ok": False, "error": "socket_missing"}

    channel = grpc.aio.insecure_channel(f"unix://{socket_path}")
    try:
        stub = vehicle_pb2_grpc.HealthServiceStub(channel)
        response = await stub.GetHealth(vehicle_pb2.Empty(), timeout=timeout_s)
        return service_name, {
            "ok": True,
            "service_name": str(response.service_name),
            "status_level": int(response.status),
            "timestamp_ms": int(response.timestamp_ms),
            "version": str(response.version),
            "details": [str(item) for item in response.details],
        }
    except grpc.aio.AioRpcError as exc:
        return service_name, {"ok": False, "error": f"grpc:{exc.code().name}"}
    finally:
        await channel.close()


def write_json_atomic(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    tmp_path.replace(path)


def parse_json_file(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    raw = path.read_text(encoding="utf-8")
    if not raw.strip():
        return {}
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError(f"expected JSON object in {path}")
    return data


def parse_bool(value: Any, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"1", "true", "yes", "on"}:
            return True
        if normalized in {"0", "false", "no", "off"}:
            return False
    return default


def redact_payload(
    payload: Any,
    *,
    include_exact_locations: bool,
    include_tokens: bool,
    include_ssids: bool,
    key_hint: str = "",
) -> Any:
    if isinstance(payload, dict):
        redacted: dict[str, Any] = {}
        for raw_key, value in payload.items():
            key = str(raw_key)
            key_lower = key.lower()
            if not include_tokens and any(hint in key_lower for hint in TOKEN_KEY_HINTS):
                redacted[key] = "[REDACTED]"
                continue
            if not include_ssids and any(hint in key_lower for hint in SSID_KEY_HINTS):
                redacted[key] = "[REDACTED]"
                continue
            if not include_exact_locations and any(
                hint in key_lower for hint in LOCATION_KEY_HINTS
            ):
                redacted[key] = "[REDACTED]"
                continue
            redacted[key] = redact_payload(
                value,
                include_exact_locations=include_exact_locations,
                include_tokens=include_tokens,
                include_ssids=include_ssids,
                key_hint=key_lower,
            )
        return redacted
    if isinstance(payload, list):
        return [
            redact_payload(
                value,
                include_exact_locations=include_exact_locations,
                include_tokens=include_tokens,
                include_ssids=include_ssids,
                key_hint=key_hint,
            )
            for value in payload
        ]
    if (
        not include_exact_locations
        and key_hint in LOCATION_KEY_HINTS
        and isinstance(payload, (int, float, str))
    ):
        return "[REDACTED]"
    return payload


def export_diagnostic_bundle(
    *,
    health_snapshot: Mapping[str, Any] | None,
    health_snapshot_path: Path,
    telemetry_snapshot_path: Path,
    storage_snapshot_path: Path,
    bundle_dir: Path,
    request: Mapping[str, Any],
    include_exact_locations: bool,
    include_tokens: bool,
    include_ssids: bool,
) -> dict[str, Any]:
    now_ms = int(time.time() * 1000)
    warnings: list[str] = []

    live_health = dict(health_snapshot) if isinstance(health_snapshot, Mapping) else None
    file_health = parse_json_file(health_snapshot_path)
    health_payload = live_health if live_health is not None else file_health
    if health_payload is None:
        warnings.append(f"health snapshot missing: {health_snapshot_path}")
        health_payload = {}

    telemetry_payload = parse_json_file(telemetry_snapshot_path)
    if telemetry_payload is None:
        warnings.append(f"telemetry snapshot missing: {telemetry_snapshot_path}")
        telemetry_payload = {}

    storage_payload = parse_json_file(storage_snapshot_path)
    if storage_payload is None:
        warnings.append(f"storage snapshot missing: {storage_snapshot_path}")
        storage_payload = {}

    redaction = {
        "include_exact_locations": include_exact_locations,
        "include_tokens": include_tokens,
        "include_ssids": include_ssids,
    }

    manifest = {
        "generated_ts_ms": now_ms,
        "service_name": SERVICE_NAME,
        "platform": {
            "python_version": sys.version.split()[0],
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
        },
        "redaction": redaction,
        "request": redact_payload(
            dict(request),
            include_exact_locations=include_exact_locations,
            include_tokens=include_tokens,
            include_ssids=include_ssids,
        ),
        "warnings": warnings,
    }

    health_export = redact_payload(
        health_payload,
        include_exact_locations=include_exact_locations,
        include_tokens=include_tokens,
        include_ssids=include_ssids,
    )
    telemetry_export = redact_payload(
        telemetry_payload,
        include_exact_locations=include_exact_locations,
        include_tokens=include_tokens,
        include_ssids=include_ssids,
    )
    storage_export = redact_payload(
        storage_payload,
        include_exact_locations=include_exact_locations,
        include_tokens=include_tokens,
        include_ssids=include_ssids,
    )

    bundle_dir.mkdir(parents=True, exist_ok=True)
    bundle_name = f"diag-bundle-{now_ms}"
    staging_dir = Path(tempfile.mkdtemp(prefix=f"{bundle_name}-", dir=str(bundle_dir)))
    bundle_path = bundle_dir / f"{bundle_name}.tar.gz"
    try:
        write_json_atomic(staging_dir / "manifest.json", manifest)
        write_json_atomic(staging_dir / "health_snapshot.json", health_export)
        write_json_atomic(staging_dir / "telemetry_snapshot.json", telemetry_export)
        write_json_atomic(staging_dir / "storage_snapshot.json", storage_export)

        with tarfile.open(bundle_path, "w:gz") as archive:
            archive.add(staging_dir / "manifest.json", arcname="manifest.json")
            archive.add(staging_dir / "health_snapshot.json", arcname="health_snapshot.json")
            archive.add(
                staging_dir / "telemetry_snapshot.json",
                arcname="telemetry_snapshot.json",
            )
            archive.add(staging_dir / "storage_snapshot.json", arcname="storage_snapshot.json")
    finally:
        shutil.rmtree(staging_dir, ignore_errors=True)

    return {
        "ok": True,
        "generated_ts_ms": now_ms,
        "bundle_path": str(bundle_path),
        "redaction": redaction,
        "warnings": warnings,
    }


async def bundle_export_loop(
    *,
    config: Mapping[str, Any],
    health_snapshot_path: Path,
    telemetry_snapshot_path: Path,
    storage_snapshot_path: Path,
    bundle_dir: Path,
    request_path: Path,
    result_path: Path,
    health_state: dict[str, Any],
    logger: logging.Logger,
) -> None:
    poll_interval_s = float(config.get("bundle_poll_interval_s", 1.0))
    default_include_exact_locations = parse_bool(
        config.get("bundle_include_exact_locations"), False
    )
    default_include_tokens = parse_bool(config.get("bundle_include_tokens"), False)
    default_include_ssids = parse_bool(config.get("bundle_include_ssids"), False)

    while True:
        try:
            request = parse_json_file(request_path)
            if request is not None:
                include_exact_locations = parse_bool(
                    request.get("include_exact_locations"),
                    default_include_exact_locations,
                )
                include_tokens = parse_bool(
                    request.get("include_tokens"),
                    default_include_tokens,
                )
                include_ssids = parse_bool(
                    request.get("include_ssids"),
                    default_include_ssids,
                )

                result = await asyncio.to_thread(
                    export_diagnostic_bundle,
                    health_snapshot=health_state.get("snapshot"),
                    health_snapshot_path=health_snapshot_path,
                    telemetry_snapshot_path=telemetry_snapshot_path,
                    storage_snapshot_path=storage_snapshot_path,
                    bundle_dir=bundle_dir,
                    request=request,
                    include_exact_locations=include_exact_locations,
                    include_tokens=include_tokens,
                    include_ssids=include_ssids,
                )
                write_json_atomic(result_path, result)

                health_state["last_bundle_ts_ms"] = int(result["generated_ts_ms"])
                health_state["last_bundle_status"] = "ok"
                health_state["last_bundle_path"] = str(result["bundle_path"])
                health_state["last_bundle_request_reason"] = str(
                    request.get("reason", "unspecified")
                )

                with contextlib.suppress(FileNotFoundError):
                    request_path.unlink()
        except Exception as exc:  # pragma: no cover - defensive for diagnostics path
            logger.exception("bundle export failed: %s", exc)
            error_ts_ms = int(time.time() * 1000)
            error_payload = {
                "ok": False,
                "generated_ts_ms": error_ts_ms,
                "error": str(exc),
            }
            with contextlib.suppress(Exception):
                write_json_atomic(result_path, error_payload)
            health_state["last_bundle_ts_ms"] = error_ts_ms
            health_state["last_bundle_status"] = "error"
            with contextlib.suppress(FileNotFoundError):
                request_path.unlink()

        await asyncio.sleep(poll_interval_s)


async def health_snapshot_loop(
    snapshot_path: Path,
    heartbeat_dir: Path,
    service_socket_dir: Path,
    stale_after_ms: int,
    interval_s: float,
    grpc_probe_enabled: bool,
    grpc_probe_timeout_s: float,
    health_state: dict[str, Any],
    logger: logging.Logger,
) -> None:
    snapshot_path.parent.mkdir(parents=True, exist_ok=True)

    while True:
        snapshot = build_health_snapshot(
            stale_after_ms=stale_after_ms,
            heartbeat_dir=heartbeat_dir,
        )

        if grpc_probe_enabled:
            tasks = [
                _fetch_service_health_report(
                    service_name=service_name,
                    socket_path=service_socket_dir / f"{service_name}.grpc.sock",
                    timeout_s=grpc_probe_timeout_s,
                )
                for service_name in TRACKED_SERVICES
            ]
            results = await asyncio.gather(*tasks, return_exceptions=True)
            reports: dict[str, dict[str, Any]] = {}
            for item in results:
                if isinstance(item, BaseException):
                    logger.warning("grpc health probe task failed: %s", item)
                    continue
                service_name, report = item
                reports[str(service_name)] = dict(report)
            _merge_grpc_service_reports(snapshot, reports)

        health_state["snapshot"] = snapshot

        write_json_atomic(snapshot_path, snapshot)

        logger.debug("health snapshot updated", extra={"snapshot_path": str(snapshot_path)})
        await asyncio.sleep(interval_s)


if HAS_GRPC:
    class HealthServicer(vehicle_pb2_grpc.HealthServiceServicer):  # type: ignore[misc]
        def __init__(
            self, service_name: str, logger: logging.Logger, health_state: dict[str, Any]
        ) -> None:
            self._service_name = service_name
            self._logger = logger
            self._health_state = health_state
            self._version = os.environ.get("RETROCAR_VERSION", "0.1.0")

        def _report(self) -> Any:
            summary = self._health_state.get("snapshot", {}).get("summary", {})
            ok = int(summary.get("ok", 0))
            total = int(summary.get("total", 0))
            stale = int(summary.get("stale", 0))
            missing = int(summary.get("missing", 0))

            return vehicle_pb2.HealthReport(
                service_name=self._service_name,
                status=vehicle_pb2.HEALTH_STATUS_LEVEL_OK,
                version=self._version,
                timestamp_ms=int(time.time() * 1000),
                details=[
                    "diagd gRPC health endpoint online",
                    f"ok={ok} total={total} stale={stale} missing={missing}",
                    f"last_bundle_status={self._health_state.get('last_bundle_status', 'none')}",
                    f"last_bundle_ts_ms={int(self._health_state.get('last_bundle_ts_ms', 0))}",
                    f"last_bundle_path={self._health_state.get('last_bundle_path', 'none')}",
                ],
            )

        async def GetHealth(self, request: Any, context: Any) -> Any:  # noqa: N802
            del request
            self._logger.info("GetHealth called")
            return self._report()

        async def WatchHealth(self, request: Any, context: Any) -> Any:  # noqa: N802
            del request
            self._logger.info("WatchHealth stream opened")
            while True:
                yield self._report()
                await asyncio.sleep(2.0)


async def grpc_server_loop(
    socket_path: Path, logger: logging.Logger, health_state: dict[str, Any]
) -> None:
    if not HAS_GRPC:
        raise RuntimeError("gRPC dependencies unavailable")

    socket_path.parent.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(FileNotFoundError):
        socket_path.unlink()

    server = grpc.aio.server(options=(("grpc.so_reuseport", 0),))
    vehicle_pb2_grpc.add_HealthServiceServicer_to_server(
        HealthServicer(SERVICE_NAME, logger, health_state), server
    )

    bound_port = server.add_insecure_port(f"unix://{socket_path}")
    if bound_port == 0:
        raise RuntimeError(f"failed to bind UDS socket: {socket_path}")

    await server.start()
    logger.info("gRPC health server started", extra={"socket_path": str(socket_path)})
    try:
        await server.wait_for_termination()
    finally:
        await server.stop(grace=3)
        with contextlib.suppress(FileNotFoundError):
            socket_path.unlink()


def parse_args() -> tuple[Path, Path, Path, Path, Path, Path, Path, Path, Path]:
    parser = ServiceRuntime.build_arg_parser(SERVICE_NAME)
    parser.add_argument(
        "--grpc-socket",
        type=Path,
        default=DEFAULT_GRPC_SOCKET,
        help="Unix socket path for gRPC health service",
    )
    parser.add_argument(
        "--health-snapshot",
        type=Path,
        default=DEFAULT_HEALTH_SNAPSHOT,
        help="JSON file where service health snapshot is published",
    )
    parser.add_argument(
        "--telemetry-snapshot",
        type=Path,
        default=DEFAULT_TELEMETRY_SNAPSHOT,
        help="JSON file consumed for telemetry diagnostics export",
    )
    parser.add_argument(
        "--storage-snapshot",
        type=Path,
        default=DEFAULT_STORAGE_SNAPSHOT,
        help="JSON file consumed for storage diagnostics export",
    )
    parser.add_argument(
        "--bundle-dir",
        type=Path,
        default=DEFAULT_BUNDLE_DIR,
        help="directory where diagnostic bundles are written",
    )
    parser.add_argument(
        "--bundle-request-json",
        type=Path,
        default=DEFAULT_BUNDLE_REQUEST,
        help="request trigger JSON path for diagnostic export",
    )
    parser.add_argument(
        "--bundle-result-json",
        type=Path,
        default=DEFAULT_BUNDLE_RESULT,
        help="result JSON path for diagnostic export",
    )
    args = parser.parse_args()
    return (
        args.config,
        args.heartbeat_path,
        args.grpc_socket,
        args.health_snapshot,
        args.telemetry_snapshot,
        args.storage_snapshot,
        args.bundle_dir,
        args.bundle_request_json,
        args.bundle_result_json,
    )


async def async_main() -> int:
    (
        config_path,
        heartbeat_path,
        grpc_socket,
        health_snapshot,
        telemetry_snapshot,
        storage_snapshot,
        bundle_dir,
        bundle_request_json,
        bundle_result_json,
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
    stale_after_ms = int(config.get("stale_after_ms", 6000))
    snapshot_interval_s = float(config.get("snapshot_interval_s", 1.0))
    heartbeat_dir = heartbeat_path.parent
    service_socket_dir = Path(str(config.get("service_socket_dir", DEFAULT_SERVICE_SOCKET_DIR)))
    grpc_probe_enabled = parse_bool(config.get("grpc_probe_enabled"), HAS_GRPC)
    grpc_probe_timeout_s = float(config.get("grpc_probe_timeout_s", 0.3))
    health_state: dict[str, Any] = {}

    if HAS_GRPC:
        service_task = asyncio.create_task(
            grpc_server_loop(grpc_socket, logger, health_state), name=f"{SERVICE_NAME}-grpc-loop"
        )
    else:
        logger.warning(
            "gRPC modules unavailable; running fallback loop only (generate stubs first)"
        )
        service_task = asyncio.create_task(
            service_loop(config, logger),
            name=f"{SERVICE_NAME}-loop",
        )

    heartbeat_task = asyncio.create_task(runtime.heartbeat_loop(), name=f"{SERVICE_NAME}-heartbeat")
    snapshot_task = asyncio.create_task(
        health_snapshot_loop(
            snapshot_path=health_snapshot,
            heartbeat_dir=heartbeat_dir,
            service_socket_dir=service_socket_dir,
            stale_after_ms=stale_after_ms,
            interval_s=snapshot_interval_s,
            grpc_probe_enabled=grpc_probe_enabled,
            grpc_probe_timeout_s=grpc_probe_timeout_s,
            health_state=health_state,
            logger=logger,
        ),
        name=f"{SERVICE_NAME}-snapshot",
    )
    bundle_task = asyncio.create_task(
        bundle_export_loop(
            config=config,
            health_snapshot_path=health_snapshot,
            telemetry_snapshot_path=telemetry_snapshot,
            storage_snapshot_path=storage_snapshot,
            bundle_dir=bundle_dir,
            request_path=bundle_request_json,
            result_path=bundle_result_json,
            health_state=health_state,
            logger=logger,
        ),
        name=f"{SERVICE_NAME}-bundle-export",
    )

    await runtime.wait_for_stop()

    for task in (heartbeat_task, service_task, snapshot_task, bundle_task):
        task.cancel()
    await asyncio.gather(
        heartbeat_task,
        service_task,
        snapshot_task,
        bundle_task,
        return_exceptions=True,
    )
    logger.info("shutdown complete")
    return 0


def main() -> int:
    return asyncio.run(async_main())


if __name__ == "__main__":
    raise SystemExit(main())
