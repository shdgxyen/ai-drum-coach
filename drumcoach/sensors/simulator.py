"""Deterministic, non-sleeping sensor simulator for demos and tests."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
import math

from drumcoach.dataio.schema import HitEvent

from .base import InputSource, SensorEvent, monotonic_ms


_DEFAULT_PEAKS = {"weak": 200.0, "normal": 1600.0, "strong": 2800.0}


class SimulatorHitSource(InputSource):
    """Emit scheduled hits when the session-relative clock reaches each beat."""

    def __init__(
        self,
        bpm: float = 100.0,
        *,
        note_count: int | None = 32,
        start_delay_ms: int = 0,
        pad: str = "center",
        note_schedule: Iterable[object] | None = None,
        force_pattern: Iterable[str] = ("normal",),
        flip_every: int | None = None,
        force_peaks: Mapping[str, float] | None = None,
        clock: Callable[[], int] = monotonic_ms,
        max_events_per_poll: int = 128,
    ) -> None:
        super().__init__()
        if (
            isinstance(bpm, bool)
            or not isinstance(bpm, (int, float))
            or not math.isfinite(float(bpm))
            or bpm <= 0
        ):
            raise ValueError("bpm must be a finite number greater than zero")
        if note_count is not None and (
            isinstance(note_count, bool)
            or not isinstance(note_count, int)
            or note_count < 0
        ):
            raise ValueError("note_count must be a non-negative integer or None")
        if start_delay_ms < 0:
            raise ValueError("start_delay_ms cannot be negative")
        if flip_every is not None and flip_every <= 0:
            raise ValueError("flip_every must be positive")
        pattern = tuple(str(value).lower() for value in force_pattern)
        if not pattern or any(value not in {"weak", "normal", "strong"} for value in pattern):
            raise ValueError("force_pattern must contain weak, normal, or strong")

        self.bpm = float(bpm)
        self.interval_ms = 60_000.0 / self.bpm
        self.note_schedule = self._normalise_schedule(note_schedule, pad)
        self.note_count = (
            len(self.note_schedule) if self.note_schedule is not None else note_count
        )
        self.start_delay_ms = int(start_delay_ms)
        self.pad = str(pad or "center")
        self.force_pattern = pattern
        self.flip_every = flip_every
        self.max_events_per_poll = max(1, int(max_events_per_poll))
        self._peaks = dict(_DEFAULT_PEAKS)
        if force_peaks:
            self._peaks.update(
                {str(key).lower(): float(value) for key, value in force_peaks.items()}
            )
        self._clock = clock
        self._clock_origin_ms: int | None = None
        self._next_index = 0

    @staticmethod
    def _normalise_schedule(
        note_schedule: Iterable[object] | None,
        default_pad: str,
    ) -> tuple[tuple[float, str], ...] | None:
        """Return ``(time_ms, lane)`` entries without importing chart classes."""

        if note_schedule is None:
            return None
        entries: list[tuple[float, str]] = []
        for index, note in enumerate(note_schedule):
            if isinstance(note, Mapping):
                value = note.get("time_ms")
                lane_value = note.get("lane", default_pad)
            else:
                value = getattr(note, "time_ms", None)
                lane_value = getattr(note, "lane", default_pad)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise TypeError(f"note_schedule item {index} needs numeric time_ms")
            time_ms = float(value)
            if not math.isfinite(time_ms) or time_ms < 0:
                raise ValueError(
                    f"note_schedule item {index} time_ms must be finite and non-negative"
                )
            lane = str(lane_value or default_pad)
            entries.append((time_ms, lane))
        if [time_ms for time_ms, _ in entries] != sorted(
            time_ms for time_ms, _ in entries
        ):
            raise ValueError("note_schedule must be sorted by time_ms")
        return tuple(entries)

    def start(self) -> "SimulatorHitSource":
        self._next_index = 0
        self._clock_origin_ms = int(self._clock())
        super().start()
        return self

    def reset(self) -> None:
        self._next_index = 0
        self._clock_origin_ms = int(self._clock())

    def _session_now(self, now_ms: int | None) -> int:
        if now_ms is not None:
            return max(0, int(now_ms))
        if self._clock_origin_ms is None:
            self._clock_origin_ms = int(self._clock())
        return max(0, int(self._clock()) - self._clock_origin_ms)

    def poll(self, now_ms: int | None = None) -> list[SensorEvent]:
        if not self.running:
            self.start()
        session_now = self._session_now(now_ms)
        events: list[SensorEvent] = []

        while len(events) < self.max_events_per_poll:
            if self.note_count is not None and self._next_index >= self.note_count:
                break
            if self.note_schedule is None:
                scheduled_ms = self.start_delay_ms + self._next_index * self.interval_ms
                event_pad = self.pad
            else:
                note_time_ms, event_pad = self.note_schedule[self._next_index]
                scheduled_ms = self.start_delay_ms + note_time_ms
            if scheduled_ms > session_now:
                break

            sequence = self._next_index
            force_level = self.force_pattern[sequence % len(self.force_pattern)]
            is_flip = bool(self.flip_every and (sequence + 1) % self.flip_every == 0)
            events.append(
                HitEvent(
                    ts_ms=int(round(scheduled_ms)),
                    source="simulator",
                    pad=event_pad,
                    peak=self._peaks.get(force_level),
                    force_level=force_level,
                    raw={
                        "scheduled": True,
                        "sequence": sequence,
                        "simulated_flip": is_flip,
                    },
                )
            )
            self._next_index += 1

        return events


# Shorter name kept for callers that treat all source classes uniformly.
SimulatorSource = SimulatorHitSource


__all__ = ["SimulatorHitSource", "SimulatorSource"]
