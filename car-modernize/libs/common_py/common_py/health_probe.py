from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[3]
GEN_PY_DIR = ROOT_DIR / "gen" / "python"
DEFAULT_HEALTH_SOCKET = Path("/run/retrocar/diagd.grpc.sock")

if str(GEN_PY_DIR) not in sys.path:
    sys.path.insert(0, str(GEN_PY_DIR))

try:
    import grpc  # type: ignore[import-untyped]
    import vehicle_pb2  # type: ignore[import-not-found]
    import vehicle_pb2_grpc  # type: ignore[import-not-found]

    HAS_GRPC = True
except ImportError:
    HAS_GRPC = False


HealthDetailProvider = Callable[[], Sequence[str]]


if HAS_GRPC:
    class BasicHealthServicer(vehicle_pb2_grpc.HealthServiceServicer):  # type: ignore[misc]
        def __init__(
            self,
            service_name: str,
            detail_provider: HealthDetailProvider | None = None,
            watch_interval_s: float = 2.0,
        ) -> None:
            self._service_name = service_name
            self._detail_provider = detail_provider
            self._watch_interval_s = watch_interval_s
            self._version = os.environ.get("RETROCAR_VERSION", "0.1.0")

        def _report(self) -> object:
            details: list[str]
            if self._detail_provider is None:
                details = [f"{self._service_name} health endpoint online"]
            else:
                details = list(self._detail_provider())
                if not details:
                    details = [f"{self._service_name} health endpoint online"]

            return vehicle_pb2.HealthReport(
                service_name=self._service_name,
                status=vehicle_pb2.HEALTH_STATUS_LEVEL_OK,
                version=self._version,
                timestamp_ms=int(time.time() * 1000),
                details=details,
            )

        async def GetHealth(self, request: object, context: object) -> object:  # noqa: N802
            del request
            del context
            return self._report()

        async def WatchHealth(self, request: object, context: object) -> object:  # noqa: N802
            del request
            del context
            while True:
                yield self._report()
                await asyncio.sleep(self._watch_interval_s)


async def run_health_server(
    socket_path: Path,
    service_name: str,
    logger: logging.Logger,
    detail_provider: HealthDetailProvider | None = None,
) -> None:
    if not HAS_GRPC:
        raise RuntimeError("gRPC dependencies unavailable")

    socket_path.parent.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(FileNotFoundError):
        socket_path.unlink()

    server = grpc.aio.server(options=(("grpc.so_reuseport", 0),))
    vehicle_pb2_grpc.add_HealthServiceServicer_to_server(
        BasicHealthServicer(
            service_name=service_name,
            detail_provider=detail_provider,
        ),
        server,
    )

    bound_port = server.add_insecure_port(f"unix://{socket_path}")
    if bound_port == 0:
        raise RuntimeError(f"failed to bind UDS socket: {socket_path}")

    await server.start()
    logger.info("health gRPC server started", extra={"socket_path": str(socket_path)})
    try:
        await server.wait_for_termination()
    finally:
        await server.stop(grace=3)
        with contextlib.suppress(FileNotFoundError):
            socket_path.unlink()


async def query_service_health(
    socket_path: Path, timeout_s: float, logger: logging.Logger, service_label: str
) -> tuple[bool, str]:
    if not HAS_GRPC:
        return False, "grpc_unavailable"

    channel = grpc.aio.insecure_channel(f"unix://{socket_path}")
    stub = vehicle_pb2_grpc.HealthServiceStub(channel)
    try:
        response = await stub.GetHealth(vehicle_pb2.Empty(), timeout=timeout_s)
        return True, f"{response.service_name}:{response.status}"
    except grpc.aio.AioRpcError as exc:
        logger.warning("%s health query failed: %s", service_label, exc.code().name)
        return False, exc.code().name
    finally:
        await channel.close()


async def query_diagd_health(
    socket_path: Path, timeout_s: float, logger: logging.Logger
) -> tuple[bool, str]:
    return await query_service_health(socket_path, timeout_s, logger, service_label="diagd")
