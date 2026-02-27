from __future__ import annotations

import asyncio
import contextlib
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

from mcus.headlight_mcu.firmware import HeadlightCommandResult, HeadlightMCUFirmware

SERVICE_NAME = "headlightd"
DEFAULT_GRPC_SOCKET = Path("/run/retrocar/headlightd.grpc.sock")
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


def _build_headlight_status(snapshot: Mapping[str, Any]) -> Any:
    fault_code = str(snapshot.get("fault_code", ""))
    return vehicle_pb2.HeadlightStatus(
        state=str(snapshot.get("state", "DOWN")),
        oem_override_active=bool(snapshot.get("oem_override_active", False)),
        fault_active=bool(snapshot.get("fault_active", False)),
        fault_code=fault_code,
        timestamp_ms=int(time.time() * 1000),
    )


def _merge_controller_health(
    health_state: dict[str, Any],
    snapshot: Mapping[str, Any],
) -> None:
    health_state["headlight_state"] = str(snapshot.get("state", "DOWN"))
    health_state["oem_override_active"] = bool(snapshot.get("oem_override_active", False))
    health_state["fault_active"] = bool(snapshot.get("fault_active", False))
    health_state["fault_code"] = str(snapshot.get("fault_code", ""))
    health_state["auto_mode_enabled"] = bool(snapshot.get("auto_mode_enabled", False))
    health_state["ignition_on"] = bool(snapshot.get("ignition_on", True))
    health_state["down_requested_on_ignition_off"] = bool(
        snapshot.get("down_requested_on_ignition_off", False)
    )
    health_state["flash_return_pending"] = bool(snapshot.get("flash_return_pending", False))


async def service_loop(
    config: Mapping[str, Any],
    health_socket: Path,
    logger: logging.Logger,
    health_state: dict[str, Any],
    controller: HeadlightMCUFirmware,
    controller_lock: asyncio.Lock,
) -> None:
    interval = float(config.get("tick_interval_s", 0.2))
    timeout_s = float(config.get("diagd_timeout_s", 1.5))
    logger.info("service loop started")
    while True:
        async with controller_lock:
            controller.tick()
            _merge_controller_health(health_state, controller.snapshot())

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
    return [
        "headlightd service loop online",
        f"diagd_probe_ok={bool(health_state.get('diagd_health_ok', False))}",
        f"diagd_probe_detail={health_state.get('diagd_detail', 'unknown')}",
        f"last_probe_ts_ms={int(health_state.get('last_probe_ts_ms', 0))}",
        f"headlight_state={health_state.get('headlight_state', 'DOWN')}",
        f"oem_override_active={bool(health_state.get('oem_override_active', False))}",
        f"fault_active={bool(health_state.get('fault_active', False))}",
        f"fault_code={health_state.get('fault_code', '')}",
        f"auto_mode_enabled={bool(health_state.get('auto_mode_enabled', False))}",
        f"ignition_on={bool(health_state.get('ignition_on', True))}",
        (
            "down_requested_on_ignition_off="
            f"{bool(health_state.get('down_requested_on_ignition_off', False))}"
        ),
        f"flash_return_pending={bool(health_state.get('flash_return_pending', False))}",
        f"last_command_ts_ms={int(health_state.get('last_command_ts_ms', 0))}",
        f"last_command_result={health_state.get('last_command_result', 'none')}",
        f"last_command_accepted={bool(health_state.get('last_command_accepted', True))}",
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


    class HeadlightServicer(vehicle_pb2_grpc.HeadlightServiceServicer):  # type: ignore[misc]
        def __init__(
            self,
            controller: HeadlightMCUFirmware,
            health_state: dict[str, Any],
            controller_lock: asyncio.Lock,
        ) -> None:
            self._controller = controller
            self._health_state = health_state
            self._controller_lock = controller_lock

        async def Command(self, request: Any, context: Any) -> Any:  # noqa: N802
            del context

            now_ms = int(time.time() * 1000)
            action = int(request.action)
            result: HeadlightCommandResult

            async with self._controller_lock:
                if bool(request.bypass_automation):
                    result = self._controller.set_oem_override(True)
                else:
                    if self._controller.snapshot().get("oem_override_active", False):
                        self._controller.set_oem_override(False)

                    if action == int(vehicle_pb2.HEADLIGHT_ACTION_UP):
                        result = self._controller.command_up()
                    elif action == int(vehicle_pb2.HEADLIGHT_ACTION_DOWN):
                        result = self._controller.command_down()
                    elif action == int(vehicle_pb2.HEADLIGHT_ACTION_FLASH):
                        result = self._controller.command_flash(
                            user_initiated=bool(request.user_initiated),
                        )
                    elif action == int(vehicle_pb2.HEADLIGHT_ACTION_AUTO):
                        result = self._controller.command_auto(enabled=True)
                    else:
                        result = HeadlightCommandResult(accepted=False, reason="UNKNOWN_ACTION")

                self._controller.tick()
                snapshot = self._controller.snapshot()
                _merge_controller_health(self._health_state, snapshot)
                self._health_state["last_command_ts_ms"] = now_ms
                self._health_state["last_command_result"] = result.reason
                self._health_state["last_command_accepted"] = bool(result.accepted)

            return _build_headlight_status(snapshot)

        async def Status(self, request: Any, context: Any) -> Any:  # noqa: N802
            del request
            del context
            async with self._controller_lock:
                self._controller.tick()
                snapshot = self._controller.snapshot()
                _merge_controller_health(self._health_state, snapshot)
            return _build_headlight_status(snapshot)


async def grpc_server_loop(
    socket_path: Path,
    logger: logging.Logger,
    health_state: dict[str, Any],
    controller: HeadlightMCUFirmware,
    controller_lock: asyncio.Lock,
) -> None:
    if not HAS_PROTO_GRPC:
        raise RuntimeError("gRPC dependencies unavailable")

    socket_path.parent.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(FileNotFoundError):
        socket_path.unlink()

    server = grpc.aio.server(options=(("grpc.so_reuseport", 0),))
    vehicle_pb2_grpc.add_HealthServiceServicer_to_server(HealthServicer(health_state), server)
    vehicle_pb2_grpc.add_HeadlightServiceServicer_to_server(
        HeadlightServicer(
            controller=controller,
            health_state=health_state,
            controller_lock=controller_lock,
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


def parse_args() -> tuple[Path, Path, Path, Path]:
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
        help="Unix socket path for headlightd health service",
    )
    args = parser.parse_args()
    return args.config, args.heartbeat_path, args.health_socket, args.grpc_socket


async def async_main() -> int:
    config_path, heartbeat_path, health_socket, grpc_socket = parse_args()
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

    controller = HeadlightMCUFirmware(
        move_timeout_s=float(config.get("headlight_move_timeout_s", 1.8)),
        simulate_limit_switches=_parse_bool(config.get("headlight_simulate_limit_switches"), True),
        simulated_move_duration_s=float(config.get("headlight_simulated_move_duration_s", 0.35)),
        reversal_cooldown_s=float(config.get("headlight_reversal_cooldown_s", 0.25)),
        flash_hold_s=float(config.get("headlight_flash_hold_s", 0.18)),
    )
    controller.set_ignition(_parse_bool(config.get("headlight_initial_ignition_on"), True))
    if _parse_bool(config.get("headlight_initial_oem_override"), False):
        controller.set_oem_override(True)

    health_state: dict[str, Any] = {
        "last_command_result": "none",
        "last_command_accepted": True,
    }
    _merge_controller_health(health_state, controller.snapshot())
    controller_lock = asyncio.Lock()

    service_task = asyncio.create_task(
        service_loop(
            config,
            health_socket,
            logger,
            health_state,
            controller,
            controller_lock,
        ),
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
                controller,
                controller_lock,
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
