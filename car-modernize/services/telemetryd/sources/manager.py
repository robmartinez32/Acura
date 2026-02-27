from __future__ import annotations

import asyncio
import logging
from collections.abc import Mapping
from typing import Any

from .base import SensorFrame, SensorSource


class SourceManager:
    def __init__(
        self,
        sources: list[SensorSource],
        logger: logging.Logger | None = None,
        read_timeout_s: float = 1.0,
    ) -> None:
        self._sources = sources
        self._started_sources: list[SensorSource] = []
        self._logger = logger or logging.getLogger("telemetryd.sources")
        self._read_timeout_s = max(0.1, read_timeout_s)

    async def start(self) -> None:
        for source in self._sources:
            if await source.probe():
                await source.start()
                self._started_sources.append(source)

    async def stop(self) -> None:
        for source in self._started_sources:
            await source.stop()
        self._started_sources.clear()

    async def collect_once(self) -> list[SensorFrame]:
        frames: list[SensorFrame] = []
        if not self._started_sources:
            return frames

        results = await asyncio.gather(
            *(
                asyncio.wait_for(
                    source.read(),
                    timeout=self._read_timeout_s,
                )
                for source in self._started_sources
            ),
            return_exceptions=True,
        )

        for index, source in enumerate(self._started_sources):
            result = results[index]
            if isinstance(result, BaseException):
                self._logger.warning("source read failed: %s (%s)", source.name, result)
                continue
            frames.append(result)
        return frames

    async def health_summary(self) -> dict[str, str]:
        summary: dict[str, str] = {}
        for source in self._sources:
            summary[source.name] = await source.health()
        return summary

    async def diagnostics_summary(self) -> dict[str, dict[str, Any]]:
        summary: dict[str, dict[str, Any]] = {}
        for source in self._sources:
            diagnostics_fn = getattr(source, "diagnostics", None)
            if not callable(diagnostics_fn):
                continue
            try:
                diagnostics_result = diagnostics_fn()
                if asyncio.iscoroutine(diagnostics_result):
                    diagnostics_result = await diagnostics_result
                if isinstance(diagnostics_result, Mapping):
                    summary[source.name] = {
                        str(key): value
                        for key, value in diagnostics_result.items()
                    }
            except Exception as exc:
                self._logger.warning(
                    "source diagnostics failed: %s (%s)",
                    source.name,
                    exc,
                )
        return summary
