"""Dependency-free trajectory feature and template helpers."""

from __future__ import annotations

from collections import deque
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
import math


@dataclass(frozen=True, slots=True)
class TrajectoryPoint:
    ts_ms: int
    x: float
    y: float
    confidence: float = 1.0


@dataclass(frozen=True, slots=True)
class TrajectoryAnalysis:
    detected: bool
    point_count: int
    path_length_px: float
    duration_ms: int
    average_speed_px_s: float
    bounds: tuple[float, float, float, float] | None
    similarity: float | None = None


def _coerce_point(value: object, fallback_ts: int = 0) -> TrajectoryPoint:
    if isinstance(value, TrajectoryPoint):
        return value
    if isinstance(value, Mapping):
        return TrajectoryPoint(
            int(value.get("ts_ms", fallback_ts)),
            float(value["x"]),
            float(value["y"]),
            float(value.get("confidence", 1.0)),
        )
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        if len(value) == 2:
            return TrajectoryPoint(fallback_ts, float(value[0]), float(value[1]))
        if len(value) >= 3:
            return TrajectoryPoint(int(value[0]), float(value[1]), float(value[2]))
    return TrajectoryPoint(
        int(getattr(value, "ts_ms", fallback_ts)),
        float(getattr(value, "x")),
        float(getattr(value, "y")),
        float(getattr(value, "confidence", 1.0)),
    )


def path_length(points: Iterable[object]) -> float:
    coerced = [_coerce_point(point, index) for index, point in enumerate(points)]
    return sum(
        math.hypot(current.x - previous.x, current.y - previous.y)
        for previous, current in zip(coerced, coerced[1:])
    )


def _normalise(points: list[TrajectoryPoint]) -> list[tuple[float, float]]:
    if not points:
        return []
    xs = [point.x for point in points]
    ys = [point.y for point in points]
    center_x = (min(xs) + max(xs)) / 2.0
    center_y = (min(ys) + max(ys)) / 2.0
    scale = max(max(xs) - min(xs), max(ys) - min(ys), 1e-9)
    return [((point.x - center_x) / scale, (point.y - center_y) / scale) for point in points]


def _resample(points: list[tuple[float, float]], count: int) -> list[tuple[float, float]]:
    if not points or count <= 0:
        return []
    if len(points) == 1:
        return [points[0]] * count
    if count == 1:
        return [points[0]]
    result: list[tuple[float, float]] = []
    for index in range(count):
        position = index * (len(points) - 1) / (count - 1)
        left = int(math.floor(position))
        right = min(left + 1, len(points) - 1)
        fraction = position - left
        result.append(
            (
                points[left][0] * (1.0 - fraction) + points[right][0] * fraction,
                points[left][1] * (1.0 - fraction) + points[right][1] * fraction,
            )
        )
    return result


def trajectory_similarity(
    points: Iterable[object], template: Iterable[object], *, sample_count: int = 32
) -> float | None:
    """Return a simple normalized 0..1 shape similarity for an extension point."""

    actual = [_coerce_point(point, index) for index, point in enumerate(points)]
    expected = [_coerce_point(point, index) for index, point in enumerate(template)]
    if len(actual) < 2 or len(expected) < 2:
        return None
    actual_sample = _resample(_normalise(actual), max(2, int(sample_count)))
    expected_sample = _resample(_normalise(expected), max(2, int(sample_count)))
    mean_squared_distance = sum(
        (x1 - x2) ** 2 + (y1 - y2) ** 2
        for (x1, y1), (x2, y2) in zip(actual_sample, expected_sample)
    ) / len(actual_sample)
    # Normalized coordinates usually lie within +/-0.5; sqrt(2) is the worst
    # corner-to-corner distance and gives an intuitive bounded score.
    return max(0.0, min(1.0, 1.0 - math.sqrt(mean_squared_distance) / math.sqrt(2.0)))


class TrajectoryAnalyzer:
    """Rolling point buffer ready to receive color- or pose-tracker output."""

    def __init__(self, max_points: int = 300) -> None:
        self._points: deque[TrajectoryPoint] = deque(maxlen=max(2, int(max_points)))

    @property
    def points(self) -> tuple[TrajectoryPoint, ...]:
        return tuple(self._points)

    def clear(self) -> None:
        self._points.clear()

    def add_point(
        self, x: float, y: float, ts_ms: int, *, confidence: float = 1.0
    ) -> TrajectoryPoint:
        point = TrajectoryPoint(int(ts_ms), float(x), float(y), float(confidence))
        self._points.append(point)
        return point

    def extend(self, points: Iterable[object]) -> None:
        for index, value in enumerate(points):
            self._points.append(_coerce_point(value, index))

    def analyze(
        self,
        *,
        start_ms: int | None = None,
        end_ms: int | None = None,
        template: Iterable[object] | None = None,
    ) -> TrajectoryAnalysis:
        selected = [
            point
            for point in self._points
            if (start_ms is None or point.ts_ms >= start_ms)
            and (end_ms is None or point.ts_ms <= end_ms)
        ]
        if not selected:
            return TrajectoryAnalysis(False, 0, 0.0, 0, 0.0, None, None)
        distance = path_length(selected)
        duration = max(0, selected[-1].ts_ms - selected[0].ts_ms)
        bounds = (
            min(point.x for point in selected),
            min(point.y for point in selected),
            max(point.x for point in selected),
            max(point.y for point in selected),
        )
        similarity = (
            trajectory_similarity(selected, template) if template is not None else None
        )
        return TrajectoryAnalysis(
            detected=True,
            point_count=len(selected),
            path_length_px=distance,
            duration_ms=duration,
            average_speed_px_s=(distance * 1000.0 / duration) if duration else 0.0,
            bounds=bounds,
            similarity=similarity,
        )


__all__ = [
    "TrajectoryAnalysis",
    "TrajectoryAnalyzer",
    "TrajectoryPoint",
    "path_length",
    "trajectory_similarity",
]
