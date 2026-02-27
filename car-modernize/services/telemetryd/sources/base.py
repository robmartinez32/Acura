from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class SensorFrame:
    source: str
    timestamp_ms: int
    values: dict[str, float]
    confidence: dict[str, float]


class SensorSource(Protocol):
    name: str

    async def probe(self) -> bool: ...

    async def start(self) -> None: ...

    async def stop(self) -> None: ...

    async def read(self) -> SensorFrame: ...

    async def health(self) -> str: ...
