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

from services.lightingd.rgb_transport import RGBTransportClient

SERVICE_NAME = "lightingd"
DEFAULT_GRPC_SOCKET = Path("/run/retrocar/lightingd.grpc.sock")
DEFAULT_TELEMETRY_SNAPSHOT_JSON = Path("/run/retrocar/telemetry_snapshot.json")
GRPC_UNAVAILABLE_MSG = (
    "gRPC modules unavailable; health probe and server remain unavailable "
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


def _clamp_brightness(value: float) -> float:
    return max(0.0, min(1.0, value))


def _parse_bool(value: Any, default: bool) -> bool:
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


def _safe_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _static_mode_value() -> int:
    return int(vehicle_pb2.LIGHTING_MODE_STATIC) if HAS_PROTO_GRPC else 1


def _unsafe_mode_values() -> set[int]:
    if HAS_PROTO_GRPC:
        return {
            int(vehicle_pb2.LIGHTING_MODE_BREATH),
            int(vehicle_pb2.LIGHTING_MODE_RAINBOW),
            int(vehicle_pb2.LIGHTING_MODE_MUSIC_REACTIVE),
        }
    return {2, 3, 4}


def _load_vehicle_speed_mps(snapshot_path: Path) -> tuple[float | None, str]:
    if not snapshot_path.exists():
        return None, "telemetry_snapshot_missing"

    try:
        payload = json.loads(snapshot_path.read_text(encoding="utf-8"))
    except Exception:
        return None, "telemetry_snapshot_invalid"

    if not isinstance(payload, dict):
        return None, "telemetry_snapshot_invalid"

    speed_obj = payload.get("vehicle_speed_mps")
    if not isinstance(speed_obj, dict):
        return None, "telemetry_speed_missing"

    speed_value = speed_obj.get("value")
    if isinstance(speed_value, bool):
        return None, "telemetry_speed_invalid"
    if isinstance(speed_value, (int, float, str)):
        try:
            return float(speed_value), "telemetry_speed_ok"
        except ValueError:
            return None, "telemetry_speed_invalid"
    return None, "telemetry_speed_invalid"


def _apply_driving_safety_gate(
    *,
    mode: int,
    brightness: float,
    r: int,
    g: int,
    b: int,
    allow_while_driving: bool,
    config: Mapping[str, Any],
    telemetry_snapshot_path: Path,
) -> dict[str, Any]:
    threshold_mps = float(config.get("driving_speed_threshold_mps", 1.0))
    safe_brightness_cap = _clamp_brightness(float(config.get("safe_mode_brightness_cap", 0.15)))
    assume_moving_on_telemetry_loss = _parse_bool(
        config.get("assume_moving_on_telemetry_loss"),
        True,
    )
    unsafe_modes = _unsafe_mode_values()

    speed_mps, speed_reason = _load_vehicle_speed_mps(telemetry_snapshot_path)
    moving: bool | None
    if speed_mps is None:
        moving = True if assume_moving_on_telemetry_loss else None
    else:
        moving = speed_mps >= threshold_mps

    unsafe_requested = mode in unsafe_modes
    safety_override = False
    safety_reason = "none"

    if unsafe_requested and not allow_while_driving:
        if speed_mps is None:
            safety_override = True
            safety_reason = "unsafe_mode_blocked_telemetry_unknown"
        elif moving is True:
            safety_override = True
            safety_reason = "unsafe_mode_blocked_while_moving"

    if safety_override:
        mode = _static_mode_value()
        brightness = min(brightness, safe_brightness_cap)
        r = _safe_int(config.get("safe_mode_r"), r)
        g = _safe_int(config.get("safe_mode_g"), g)
        b = _safe_int(config.get("safe_mode_b"), b)

    return {
        "mode": mode,
        "brightness": _clamp_brightness(brightness),
        "r": r,
        "g": g,
        "b": b,
        "safety_override": safety_override,
        "safety_reason": safety_reason,
        "speed_mps": speed_mps,
        "speed_reason": speed_reason,
        "moving": moving,
        "unsafe_mode_enabled": unsafe_requested and allow_while_driving and not safety_override,
    }


def _merge_transport_health(
    health_state: dict[str, Any],
    transport: RGBTransportClient,
) -> None:
    health_state.update(transport.status_snapshot())


def _build_lighting_command(lighting_state: Mapping[str, Any]) -> Any:
    return vehicle_pb2.LightingCommand(
        preset_id=str(lighting_state.get("preset_id", "manual")),
        r=int(lighting_state.get("r", 0)),
        g=int(lighting_state.get("g", 0)),
        b=int(lighting_state.get("b", 0)),
        brightness=_clamp_brightness(float(lighting_state.get("brightness", 0.2))),
        mode=int(lighting_state.get("mode", vehicle_pb2.LIGHTING_MODE_OFF)),
        allowed_while_driving=bool(lighting_state.get("allow_while_driving", False)),
    )


def _build_lighting_status(lighting_state: Mapping[str, Any]) -> Any:
    return vehicle_pb2.LightingStatus(
        active_command=_build_lighting_command(lighting_state),
        unsafe_mode_enabled=bool(lighting_state.get("unsafe_mode_enabled", False)),
        timestamp_ms=int(time.time() * 1000),
    )


async def service_loop(
    config: Mapping[str, Any],
    health_socket: Path,
    logger: logging.Logger,
    health_state: dict[str, Any],
    transport: RGBTransportClient,
) -> None:
    interval = float(config.get("tick_interval_s", 5.0))
    timeout_s = float(config.get("diagd_timeout_s", 1.5))
    logger.info("service loop started")
    while True:
        transport.tick()
        _merge_transport_health(health_state, transport)
        ok, detail = await query_diagd_health(health_socket, timeout_s, logger)
        health_state["diagd_health_ok"] = ok
        health_state["diagd_detail"] = detail
        health_state["last_probe_ts_ms"] = int(time.time() * 1000)
        logger.info(
            "tick",
            extra={
                "service": SERVICE_NAME,
                "interval_s": interval,
                "diagd_health_ok": ok,
                "diagd_detail": detail,
            },
        )
        await asyncio.sleep(interval)


def build_health_details(health_state: Mapping[str, Any]) -> list[str]:
    speed_mps = health_state.get("last_vehicle_speed_mps")
    speed_label = "n/a" if speed_mps is None else f"{float(speed_mps):.2f}"
    return [
        "lightingd service loop online",
        f"diagd_probe_ok={bool(health_state.get('diagd_health_ok', False))}",
        f"diagd_probe_detail={health_state.get('diagd_detail', 'unknown')}",
        f"last_probe_ts_ms={int(health_state.get('last_probe_ts_ms', 0))}",
        f"current_mode={health_state.get('current_mode', 'LIGHTING_MODE_OFF')}",
        f"current_brightness={float(health_state.get('current_brightness', 0.0)):.2f}",
        f"unsafe_mode_enabled={bool(health_state.get('unsafe_mode_enabled', False))}",
        f"last_safety_override={bool(health_state.get('last_safety_override', False))}",
        f"last_safety_reason={health_state.get('last_safety_reason', 'none')}",
        f"vehicle_moving={health_state.get('vehicle_moving', 'unknown')}",
        f"last_vehicle_speed_mps={speed_label}",
        f"telemetry_speed_reason={health_state.get('telemetry_speed_reason', 'unknown')}",
        f"last_command_ts_ms={int(health_state.get('last_command_ts_ms', 0))}",
        f"transport_backend={health_state.get('transport_backend', 'disabled')}",
        f"transport_link_state={health_state.get('transport_link_state', 'unknown')}",
        f"transport_tx_count={int(health_state.get('transport_tx_count', 0))}",
        f"transport_ack_count={int(health_state.get('transport_ack_count', 0))}",
        f"transport_error_count={int(health_state.get('transport_error_count', 0))}",
        f"transport_reconnect_count={int(health_state.get('transport_reconnect_count', 0))}",
        f"transport_last_error={health_state.get('transport_last_error', 'none')}",
        (
            "transport_last_ack_status_code="
            f"{int(health_state.get('transport_last_ack_status_code', -1))}"
        ),
        (
            "transport_last_ack_fault_flags="
            f"{int(health_state.get('transport_last_ack_fault_flags', 0))}"
        ),
        f"transport_last_rtt_ms={float(health_state.get('transport_last_rtt_ms', 0.0)):.3f}",
        f"transport_next_retry_ms={int(health_state.get('transport_next_retry_ms', 0))}",
        (
            "transport_watchdog_fallback_count="
            f"{int(health_state.get('transport_watchdog_fallback_count', 0))}"
        ),
        f"transport_last_command_ok={bool(health_state.get('transport_last_command_ok', True))}",
        f"transport_last_command_error={health_state.get('transport_last_command_error', 'none')}",
    ]


if HAS_PROTO_GRPC:
    class HealthServicer(vehicle_pb2_grpc.HealthServiceServicer):  # type: ignore[misc]
        def __init__(self, health_state: Mapping[str, Any]) -> None:
            self._health_state = health_state
            self._version = os.environ.get("RETROCAR_VERSION", "0.1.0")

        def _report(self) -> Any:
            return vehicle_pb2.HealthReport(
                service_name=SERVICE_NAME,
                status=vehicle_pb2.HEALTH_STATUS_LEVEL_OK,
                version=self._version,
                timestamp_ms=int(time.time() * 1000),
                details=build_health_details(self._health_state),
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


    class LightingServicer(vehicle_pb2_grpc.LightingServiceServicer):  # type: ignore[misc]
        def __init__(
            self,
            lighting_state: dict[str, Any],
            health_state: dict[str, Any],
            config: Mapping[str, Any],
            telemetry_snapshot_path: Path,
            transport: RGBTransportClient,
        ) -> None:
            self._lighting_state = lighting_state
            self._health_state = health_state
            self._config = config
            self._telemetry_snapshot_path = telemetry_snapshot_path
            self._transport = transport

        async def SetMode(self, request: Any, context: Any) -> Any:  # noqa: N802
            del context

            mode = int(request.mode)
            if mode == int(vehicle_pb2.LIGHTING_MODE_UNSPECIFIED):
                mode = int(vehicle_pb2.LIGHTING_MODE_STATIC)

            brightness = _clamp_brightness(float(request.brightness))
            decision = _apply_driving_safety_gate(
                mode=mode,
                brightness=brightness,
                r=int(request.r),
                g=int(request.g),
                b=int(request.b),
                allow_while_driving=bool(request.allowed_while_driving),
                config=self._config,
                telemetry_snapshot_path=self._telemetry_snapshot_path,
            )

            self._lighting_state["preset_id"] = str(request.preset_id or "manual")
            self._lighting_state["r"] = int(decision["r"])
            self._lighting_state["g"] = int(decision["g"])
            self._lighting_state["b"] = int(decision["b"])
            self._lighting_state["brightness"] = float(decision["brightness"])
            self._lighting_state["mode"] = int(decision["mode"])
            self._lighting_state["allow_while_driving"] = bool(request.allowed_while_driving)
            self._lighting_state["unsafe_mode_enabled"] = bool(decision["unsafe_mode_enabled"])

            self._health_state["current_mode"] = vehicle_pb2.LightingMode.Name(
                int(decision["mode"])
            )
            self._health_state["current_brightness"] = float(decision["brightness"])
            self._health_state["unsafe_mode_enabled"] = bool(decision["unsafe_mode_enabled"])
            self._health_state["last_safety_override"] = bool(decision["safety_override"])
            self._health_state["last_safety_reason"] = str(decision["safety_reason"])
            moving = decision["moving"]
            self._health_state["vehicle_moving"] = "unknown" if moving is None else bool(moving)
            self._health_state["last_vehicle_speed_mps"] = decision["speed_mps"]
            self._health_state["telemetry_speed_reason"] = str(decision["speed_reason"])
            self._health_state["last_command_ts_ms"] = int(time.time() * 1000)

            transport_result = await self._transport.apply_command(
                mode=int(decision["mode"]),
                brightness=float(decision["brightness"]),
                r=int(decision["r"]),
                g=int(decision["g"]),
                b=int(decision["b"]),
                allow_while_driving=bool(request.allowed_while_driving),
                unsafe_mode_enabled=bool(decision["unsafe_mode_enabled"]),
            )
            self._health_state["transport_last_command_ok"] = bool(
                transport_result.get("ok", False)
            )
            self._health_state["transport_last_command_error"] = str(
                transport_result.get("error", "none")
            )
            _merge_transport_health(self._health_state, self._transport)

            return _build_lighting_status(self._lighting_state)

        async def GetStatus(self, request: Any, context: Any) -> Any:  # noqa: N802
            del request
            del context
            return _build_lighting_status(self._lighting_state)


async def grpc_server_loop(
    socket_path: Path,
    logger: logging.Logger,
    health_state: dict[str, Any],
    lighting_state: dict[str, Any],
    config: Mapping[str, Any],
    telemetry_snapshot_path: Path,
    transport: RGBTransportClient,
) -> None:
    if not HAS_PROTO_GRPC:
        raise RuntimeError("gRPC dependencies unavailable")

    socket_path.parent.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(FileNotFoundError):
        socket_path.unlink()

    server = grpc.aio.server(options=(("grpc.so_reuseport", 0),))
    vehicle_pb2_grpc.add_HealthServiceServicer_to_server(HealthServicer(health_state), server)
    vehicle_pb2_grpc.add_LightingServiceServicer_to_server(
        LightingServicer(
            lighting_state=lighting_state,
            health_state=health_state,
            config=config,
            telemetry_snapshot_path=telemetry_snapshot_path,
            transport=transport,
        ),
        server,
    )

    bound_port = server.add_insecure_port(f"unix://{socket_path}")
    if bound_port == 0:
        raise RuntimeError(f"failed to bind UDS socket: {socket_path}")

    await server.start()
    logger.info("gRPC server started", extra={"socket_path": str(socket_path)})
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
        help="Unix socket path for lightingd health service",
    )
    parser.add_argument(
        "--telemetry-snapshot-json",
        type=Path,
        default=DEFAULT_TELEMETRY_SNAPSHOT_JSON,
        help="telemetry snapshot JSON path for driving-state safety gating",
    )
    args = parser.parse_args()
    return (
        args.config,
        args.heartbeat_path,
        args.health_socket,
        args.grpc_socket,
        args.telemetry_snapshot_json,
    )


async def async_main() -> int:
    config_path, heartbeat_path, health_socket, grpc_socket, telemetry_snapshot_json = parse_args()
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
    transport = RGBTransportClient(config=config, logger=logger)
    health_state: dict[str, Any] = {
        "current_mode": "LIGHTING_MODE_OFF",
        "current_brightness": 0.0,
        "unsafe_mode_enabled": False,
        "last_safety_override": False,
        "last_safety_reason": "none",
        "vehicle_moving": "unknown",
        "last_vehicle_speed_mps": None,
        "telemetry_speed_reason": "unknown",
        "transport_last_command_ok": True,
        "transport_last_command_error": "none",
    }
    _merge_transport_health(health_state, transport)
    lighting_state: dict[str, Any] = {
        "preset_id": "off",
        "r": 0,
        "g": 0,
        "b": 0,
        "brightness": 0.0,
        "mode": (
            int(vehicle_pb2.LIGHTING_MODE_OFF)
            if HAS_PROTO_GRPC
            else 0
        ),
        "allow_while_driving": False,
        "unsafe_mode_enabled": False,
    }

    service_task = asyncio.create_task(
        service_loop(config, health_socket, logger, health_state, transport),
        name=f"{SERVICE_NAME}-loop",
    )
    heartbeat_task = asyncio.create_task(runtime.heartbeat_loop(), name=f"{SERVICE_NAME}-heartbeat")
    tasks = [service_task, heartbeat_task]

    if HAS_PROTO_GRPC:
        grpc_task = asyncio.create_task(
            grpc_server_loop(
                grpc_socket,
                logger,
                health_state,
                lighting_state,
                config,
                telemetry_snapshot_json,
                transport,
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
    transport.close()
    logger.info("shutdown complete")
    return 0


def main() -> int:
    return asyncio.run(async_main())


if __name__ == "__main__":
    raise SystemExit(main())
