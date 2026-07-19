"""Windowed, rule-based wrist-flip detection for IMU events."""

from __future__ import annotations

from collections import deque
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
import math
from numbers import Real
from typing import Any

from drumcoach.dataio.schema import ImuEvent


def _field(sample: object, name: str) -> object:
    if isinstance(sample, Mapping):
        return sample.get(name)
    return getattr(sample, name, None)


def _finite(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, Real):
        return None
    result = float(value)
    return result if math.isfinite(result) else None


def _unwrapped_span(angles: list[float]) -> float:
    """Get angular span without turning the +180/-180 wrap into a false flip."""

    if not angles:
        return 0.0
    unwrapped = [angles[0]]
    for angle in angles[1:]:
        previous = unwrapped[-1]
        candidate = angle
        while candidate - previous > 180.0:
            candidate -= 360.0
        while candidate - previous < -180.0:
            candidate += 360.0
        unwrapped.append(candidate)
    return max(unwrapped) - min(unwrapped)


@dataclass(frozen=True, slots=True)
class PostureAnalysis:
    grade: str
    roll_delta_deg: float | None
    gyro_peak_dps: float | None
    sample_count: int
    severity: str
    message: str


@dataclass(frozen=True, slots=True)
class PostureHitResult:
    """A completed posture decision associated with one submitted hit."""

    hit_ts_ms: int
    analysis: PostureAnalysis
    token: object | None = None

    @property
    def grade(self) -> str:
        return self.analysis.grade


def analyze_posture(
    imu_events: Iterable[object],
    hit_ts_ms: int,
    *,
    window_before_ms: int = 300,
    window_after_ms: int = 100,
    wrist_flip_roll_delta_deg: float = 25.0,
    wrist_flip_strong_delta_deg: float = 35.0,
    gyro_flip_threshold_dps: float | None = None,
    simulated_flip: bool | None = None,
    min_roll_samples: int = 2,
) -> PostureAnalysis:
    """Analyse samples around one hit according to the specification rules."""

    if simulated_flip is not None:
        grade = "FLIP" if simulated_flip else "OK"
        return PostureAnalysis(
            grade=grade,
            roll_delta_deg=None,
            gyro_peak_dps=None,
            sample_count=0,
            severity="SIMULATED" if simulated_flip else "NONE",
            message="Wrist Flip" if simulated_flip else "Posture OK",
        )

    if window_before_ms < 0 or window_after_ms < 0:
        raise ValueError("IMU windows cannot be negative")
    threshold = float(wrist_flip_roll_delta_deg)
    strong_threshold = float(wrist_flip_strong_delta_deg)
    if threshold < 0 or strong_threshold < threshold:
        raise ValueError("strong flip threshold must be >= flip threshold >= 0")

    start = int(hit_ts_ms) - int(window_before_ms)
    end = int(hit_ts_ms) + int(window_after_ms)
    selected: list[tuple[int, object]] = []
    for sample in imu_events:
        timestamp = _finite(_field(sample, "ts_ms"))
        if timestamp is not None and start <= timestamp <= end:
            selected.append((int(timestamp), sample))
    selected.sort(key=lambda item: item[0])

    rolls = [value for _, sample in selected if (value := _finite(_field(sample, "roll"))) is not None]
    gyro_values: list[float] = []
    for _, sample in selected:
        for name in ("gx", "gz"):
            value = _finite(_field(sample, name))
            if value is not None:
                gyro_values.append(abs(value))

    roll_delta = _unwrapped_span(rolls) if len(rolls) >= min_roll_samples else None
    gyro_peak = max(gyro_values) if gyro_values else None
    roll_flip = roll_delta is not None and roll_delta > threshold
    gyro_flip = (
        gyro_flip_threshold_dps is not None
        and gyro_peak is not None
        and gyro_peak > float(gyro_flip_threshold_dps)
    )

    if roll_delta is None and (gyro_flip_threshold_dps is None or gyro_peak is None):
        return PostureAnalysis(
            "UNKNOWN", roll_delta, gyro_peak, len(selected), "UNKNOWN", "Posture Unknown"
        )

    is_flip = bool(roll_flip or gyro_flip)
    strong_flip = bool(
        is_flip and roll_delta is not None and roll_delta > strong_threshold
    )
    return PostureAnalysis(
        grade="FLIP" if is_flip else "OK",
        roll_delta_deg=roll_delta,
        gyro_peak_dps=gyro_peak,
        sample_count=len(selected),
        severity="STRONG" if strong_flip else ("FLIP" if is_flip else "NONE"),
        message="Wrist Flip" if is_flip else "Posture OK",
    )


def classify_posture(imu_events: Iterable[object], hit_ts_ms: int, **kwargs: Any) -> str:
    """Grade-only convenience wrapper around :func:`analyze_posture`."""

    return analyze_posture(imu_events, hit_ts_ms, **kwargs).grade


class PostureAnalyzer:
    """Maintain a rolling IMU buffer and classify each hit on demand."""

    def __init__(
        self,
        window_before_ms: int = 300,
        window_after_ms: int = 100,
        wrist_flip_roll_delta_deg: float = 25.0,
        wrist_flip_strong_delta_deg: float = 35.0,
        *,
        gyro_flip_threshold_dps: float | None = None,
        buffer_ms: int = 1500,
    ) -> None:
        self.window_before_ms = int(window_before_ms)
        self.window_after_ms = int(window_after_ms)
        self.wrist_flip_roll_delta_deg = float(wrist_flip_roll_delta_deg)
        self.wrist_flip_strong_delta_deg = float(wrist_flip_strong_delta_deg)
        self.gyro_flip_threshold_dps = gyro_flip_threshold_dps
        self.buffer_ms = max(
            int(buffer_ms), self.window_before_ms + self.window_after_ms + 1
        )
        self._events: deque[ImuEvent] = deque()
        self._pending: deque[tuple[int, bool | None, object | None]] = deque()
        self._ready: deque[PostureHitResult] = deque()

    @classmethod
    def from_config(cls, config: dict | None) -> "PostureAnalyzer":
        values = config or {}
        return cls(
            window_before_ms=values.get("imu_window_before_ms", 300),
            window_after_ms=values.get("imu_window_after_ms", 100),
            wrist_flip_roll_delta_deg=values.get("wrist_flip_roll_delta_deg", 25.0),
            wrist_flip_strong_delta_deg=values.get(
                "wrist_flip_strong_delta_deg", 35.0
            ),
            gyro_flip_threshold_dps=values.get("gyro_flip_threshold_dps"),
            buffer_ms=values.get("imu_buffer_ms", 1500),
        )

    @property
    def events(self) -> tuple[ImuEvent, ...]:
        return tuple(self._events)

    def clear(self) -> None:
        self._events.clear()
        self._pending.clear()
        self._ready.clear()

    def add_imu(self, event: ImuEvent) -> None:
        self._events.append(event)
        newest = max(item.ts_ms for item in self._events)
        cutoff = newest - self.buffer_ms
        if any(item.ts_ms < cutoff for item in self._events):
            self._events = deque(item for item in self._events if item.ts_ms >= cutoff)
        self._resolve_pending(newest)

    add_event = add_imu

    def extend(self, events: Iterable[ImuEvent]) -> None:
        for event in events:
            self.add_imu(event)

    def analyze(
        self,
        hit_ts_ms: int,
        *,
        simulated_flip: bool | None = None,
        imu_events: Iterable[ImuEvent] | None = None,
    ) -> PostureAnalysis:
        return analyze_posture(
            self._events if imu_events is None else imu_events,
            hit_ts_ms,
            window_before_ms=self.window_before_ms,
            window_after_ms=self.window_after_ms,
            wrist_flip_roll_delta_deg=self.wrist_flip_roll_delta_deg,
            wrist_flip_strong_delta_deg=self.wrist_flip_strong_delta_deg,
            gyro_flip_threshold_dps=self.gyro_flip_threshold_dps,
            simulated_flip=simulated_flip,
        )

    def analyze_hit(self, hit: object) -> PostureAnalysis:
        raw = getattr(hit, "raw", None)
        simulated_flip = None
        if isinstance(raw, Mapping):
            candidate = raw.get("simulated_flip", raw.get("flip"))
            if isinstance(candidate, bool):
                simulated_flip = candidate
        return self.analyze(int(getattr(hit, "ts_ms")), simulated_flip=simulated_flip)

    @staticmethod
    def _simulated_flag(hit: object) -> bool | None:
        raw = getattr(hit, "raw", None)
        if isinstance(raw, Mapping):
            candidate = raw.get("simulated_flip", raw.get("flip"))
            if isinstance(candidate, bool):
                return candidate
        return None

    def submit_hit(
        self,
        hit: int | object,
        *,
        simulated_flip: bool | None = None,
        token: object | None = None,
    ) -> PostureHitResult | None:
        """Submit a hit, deferring it until the post-hit IMU window is complete.

        Keyboard simulation is resolved immediately.  Real IMU hits return
        ``None`` until ``hit_ts_ms + window_after_ms`` has been observed; consume
        those decisions with :meth:`poll_ready`.
        """

        if isinstance(hit, int) and not isinstance(hit, bool):
            hit_ts_ms = int(hit)
        else:
            hit_ts_ms = int(getattr(hit, "ts_ms"))
            if simulated_flip is None:
                simulated_flip = self._simulated_flag(hit)
            if token is None:
                token = getattr(hit, "note_id", None)

        if simulated_flip is not None:
            return PostureHitResult(
                hit_ts_ms,
                self.analyze(hit_ts_ms, simulated_flip=simulated_flip),
                token,
            )

        latest_imu_ts = max((event.ts_ms for event in self._events), default=None)
        if latest_imu_ts is not None and latest_imu_ts >= hit_ts_ms + self.window_after_ms:
            return PostureHitResult(hit_ts_ms, self.analyze(hit_ts_ms), token)

        self._pending.append((hit_ts_ms, simulated_flip, token))
        return None

    queue_hit = submit_hit

    @property
    def pending_count(self) -> int:
        return len(self._pending)

    def _resolve_pending(self, reference_ts_ms: int, *, force: bool = False) -> None:
        unresolved: deque[tuple[int, bool | None, object | None]] = deque()
        while self._pending:
            hit_ts_ms, simulated_flip, token = self._pending.popleft()
            ready = force or reference_ts_ms >= hit_ts_ms + self.window_after_ms
            if ready:
                self._ready.append(
                    PostureHitResult(
                        hit_ts_ms,
                        self.analyze(hit_ts_ms, simulated_flip=simulated_flip),
                        token,
                    )
                )
            else:
                unresolved.append((hit_ts_ms, simulated_flip, token))
        self._pending = unresolved

    def poll_ready(
        self, now_ms: int | None = None, *, force: bool = False
    ) -> list[PostureHitResult]:
        """Return and clear all completed deferred hit decisions."""

        latest_imu_ts = max((event.ts_ms for event in self._events), default=0)
        reference = latest_imu_ts if now_ms is None else int(now_ms)
        self._resolve_pending(reference, force=force)
        results = list(self._ready)
        self._ready.clear()
        return results

    def flush_pending(self) -> list[PostureHitResult]:
        return self.poll_ready(force=True)

    def classify(self, hit_ts_ms: int, **kwargs: Any) -> str:
        return self.analyze(hit_ts_ms, **kwargs).grade


__all__ = [
    "PostureAnalysis",
    "PostureAnalyzer",
    "PostureHitResult",
    "analyze_posture",
    "classify_posture",
]
