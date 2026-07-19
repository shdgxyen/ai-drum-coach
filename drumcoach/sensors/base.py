"""Common interfaces for drum and motion input sources.

Input sources deliberately expose a small polling API so the game loop does not
need to know whether an event came from pygame, a simulator, or a serial port.
All timestamps are milliseconds in the caller's current session time base.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
import time
from typing import TypeAlias

from drumcoach.dataio.schema import HitEvent, ImuEvent


@dataclass(slots=True)
class StatusEvent:
    """A non-gameplay status message emitted by a hardware input source."""

    ts_ms: int
    message: str
    source: str = "serial"
    raw: dict | None = None


SensorEvent: TypeAlias = HitEvent | ImuEvent | StatusEvent


def monotonic_ms() -> int:
    """Return a monotonic clock value in milliseconds."""

    return int(time.perf_counter() * 1000)


class InputSource(ABC):
    """Polling interface implemented by every sensor source.

    ``poll(now_ms)`` must never block for a meaningful amount of time.  The
    optional ``now_ms`` is session-relative and is mainly useful for deterministic
    simulators and tests.
    """

    def __init__(self) -> None:
        self._running = False

    @property
    def running(self) -> bool:
        return self._running

    def start(self) -> "InputSource":
        self._running = True
        return self

    @abstractmethod
    def poll(self, now_ms: int | None = None) -> list[SensorEvent]:
        """Return all currently available events without waiting for new data."""

    def stop(self) -> None:
        self._running = False

    def close(self) -> None:
        self.stop()

    def __enter__(self) -> "InputSource":
        return self.start()

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()


__all__ = [
    "HitEvent",
    "ImuEvent",
    "InputSource",
    "SensorEvent",
    "StatusEvent",
    "monotonic_ms",
]
