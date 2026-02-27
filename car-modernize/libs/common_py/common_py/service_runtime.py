from __future__ import annotations

import argparse
import asyncio
import json
import logging
import signal
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class ServiceRuntimeConfig:
    service_name: str
    config_path: Path
    heartbeat_path: Path
    heartbeat_interval_s: float = 2.0


class ServiceRuntime:
    def __init__(self, config: ServiceRuntimeConfig) -> None:
        self._cfg = config
        self._logger = logging.getLogger(config.service_name)
        self._stopping = asyncio.Event()

    @staticmethod
    def build_arg_parser(default_name: str) -> argparse.ArgumentParser:
        parser = argparse.ArgumentParser(description=f"{default_name} runtime")
        parser.add_argument(
            "--config",
            type=Path,
            default=Path(f"/etc/retrocar/{default_name}.yaml"),
            help="Path to service configuration file",
        )
        parser.add_argument(
            "--heartbeat-path",
            type=Path,
            default=Path(f"/run/retrocar/{default_name}.heartbeat"),
            help="Heartbeat file used by external watchdogs",
        )
        return parser

    def setup_logging(self) -> None:
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )

    def install_signal_handlers(self) -> None:
        loop = asyncio.get_running_loop()

        def _request_stop() -> None:
            self._logger.info("shutdown signal received")
            self._stopping.set()

        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, _request_stop)

    def load_config(self) -> Mapping[str, Any]:
        if not self._cfg.config_path.exists():
            self._logger.warning("config not found, using defaults: %s", self._cfg.config_path)
            return {}

        raw_text = self._cfg.config_path.read_text(encoding="utf-8")
        # Code-first scaffold: JSON content is accepted now; YAML parser added in later phase.
        try:
            parsed = json.loads(raw_text)
            if isinstance(parsed, dict):
                return parsed
            self._logger.warning(
                "config JSON root is not an object; using defaults, path=%s",
                self._cfg.config_path,
            )
            return {}
        except json.JSONDecodeError:
            self._logger.warning(
                "config is not JSON; parser integration pending, path=%s",
                self._cfg.config_path,
            )
            return {}

    async def heartbeat_loop(self) -> None:
        self._cfg.heartbeat_path.parent.mkdir(parents=True, exist_ok=True)
        while not self._stopping.is_set():
            self._cfg.heartbeat_path.write_text(f"{int(time.time())}\n", encoding="utf-8")
            await asyncio.sleep(self._cfg.heartbeat_interval_s)

    async def wait_for_stop(self) -> None:
        await self._stopping.wait()

    async def run_with(self, app_loop: asyncio.Future[Any] | asyncio.Task[Any]) -> None:
        self.setup_logging()
        self.install_signal_handlers()

        heartbeat_task = asyncio.create_task(self.heartbeat_loop(), name="heartbeat-loop")
        try:
            await self.wait_for_stop()
        finally:
            heartbeat_task.cancel()
            app_loop.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await heartbeat_task
                await app_loop


# Deferred import to keep top-level dependencies minimal.
import contextlib  # noqa: E402
