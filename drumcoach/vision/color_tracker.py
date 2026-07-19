"""OpenCV HSV marker tracker for a color-taped drumstick."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass
import importlib.util
import itertools
import math
import time
from typing import Any

from drumcoach.analysis.trajectory import TrajectoryPoint


HSVRange = tuple[tuple[int, int, int], tuple[int, int, int]]


@dataclass(frozen=True, slots=True)
class ColorTrackResult:
    detected: bool
    ts_ms: int
    point: TrajectoryPoint | None
    area: float
    velocity_px_s: tuple[float, float] | None
    speed_px_s: float | None
    radius: float | None

    def as_dict(self, trajectory: Iterable[TrajectoryPoint] = ()) -> dict[str, Any]:
        point_dict = (
            {
                "x": self.point.x,
                "y": self.point.y,
                "ts_ms": self.point.ts_ms,
                "confidence": self.point.confidence,
            }
            if self.point is not None
            else None
        )
        return {
            "detected": self.detected,
            "ts_ms": self.ts_ms,
            "point": point_dict,
            "center": (self.point.x, self.point.y) if self.point is not None else None,
            "area": self.area,
            "velocity": self.velocity_px_s,
            "speed": self.speed_px_s,
            "radius": self.radius,
            "trajectory": [(point.x, point.y) for point in trajectory],
        }


@dataclass(frozen=True, slots=True)
class TrackedColorMarker:
    """One independently tracked colored marker."""

    track_id: int
    point: TrajectoryPoint
    area: float
    velocity_px_s: tuple[float, float] | None
    speed_px_s: float | None
    radius: float


@dataclass(frozen=True, slots=True)
class MultiColorTrackResult:
    """All colored markers detected in one frame."""

    ts_ms: int
    markers: tuple[TrackedColorMarker, ...]

    @property
    def detected(self) -> bool:
        return bool(self.markers)

    @property
    def count(self) -> int:
        return len(self.markers)


class ColorMarkerTracker:
    """Track one or more HSV ranges and keep a timestamped center trajectory."""

    def __init__(
        self,
        lower_hsv: tuple[int, int, int] = (5, 100, 100),
        upper_hsv: tuple[int, int, int] = (25, 255, 255),
        *,
        hsv_ranges: Iterable[HSVRange] | None = None,
        min_area: float = 80.0,
        history_size: int = 120,
        morphology_kernel: int = 5,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        ranges = tuple(hsv_ranges or ((lower_hsv, upper_hsv),))
        if not ranges:
            raise ValueError("at least one HSV range is required")
        self.hsv_ranges: tuple[HSVRange, ...] = tuple(
            (self._validate_hsv(low), self._validate_hsv(high)) for low, high in ranges
        )
        self.min_area = max(0.0, float(min_area))
        self.morphology_kernel = max(0, int(morphology_kernel))
        self._trajectory: deque[TrajectoryPoint] = deque(
            maxlen=max(2, int(history_size))
        )
        self._clock = clock
        self._origin_s = clock()

    @staticmethod
    def _validate_hsv(value: tuple[int, int, int]) -> tuple[int, int, int]:
        if len(value) != 3:
            raise ValueError("HSV bounds require exactly three values")
        result = tuple(int(component) for component in value)
        if not (0 <= result[0] <= 179 and all(0 <= component <= 255 for component in result[1:])):
            raise ValueError("HSV bounds must use H=0..179 and S/V=0..255")
        return result  # type: ignore[return-value]

    @staticmethod
    def available() -> bool:
        return importlib.util.find_spec("cv2") is not None

    @staticmethod
    def _opencv() -> Any:
        try:
            import cv2  # type: ignore[import-not-found]
        except ImportError as exc:  # pragma: no cover - optional local dependency
            raise RuntimeError(
                "Color tracking requires OpenCV (cv2); install the vision extras with "
                "'python -m pip install -r requirements-vision.txt'."
            ) from exc
        return cv2

    @property
    def trajectory(self) -> tuple[TrajectoryPoint, ...]:
        return tuple(self._trajectory)

    def clear(self) -> None:
        self._trajectory.clear()
        self._origin_s = self._clock()

    def _timestamp(self, ts_ms: int | None) -> int:
        return int(ts_ms) if ts_ms is not None else int((self._clock() - self._origin_s) * 1000)

    def create_mask(self, frame: Any) -> Any:
        """Build the cleaned binary HSV mask used for marker detection."""

        image = getattr(frame, "image", frame)
        if image is None:
            return None
        cv2 = self._opencv()
        hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
        mask = None
        for lower, upper in self.hsv_ranges:
            current = cv2.inRange(hsv, lower, upper)
            mask = current if mask is None else cv2.bitwise_or(mask, current)
        assert mask is not None
        if self.morphology_kernel >= 2:
            kernel = cv2.getStructuringElement(
                cv2.MORPH_ELLIPSE,
                (self.morphology_kernel, self.morphology_kernel),
            )
            mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
            mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
        return mask

    def track(self, frame: Any, ts_ms: int | None = None) -> ColorTrackResult:
        timestamp = self._timestamp(ts_ms)
        image = getattr(frame, "image", frame)
        frame_timestamp = getattr(frame, "ts_ms", None)
        if ts_ms is None and frame_timestamp is not None:
            timestamp = int(frame_timestamp)
        if image is None:
            return ColorTrackResult(False, timestamp, None, 0.0, None, None, None)

        cv2 = self._opencv()
        mask = self.create_mask(image)

        contour_result = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        contours = contour_result[-2]
        if not contours:
            return ColorTrackResult(False, timestamp, None, 0.0, None, None, None)
        contour = max(contours, key=cv2.contourArea)
        area = float(cv2.contourArea(contour))
        if area < self.min_area:
            return ColorTrackResult(False, timestamp, None, area, None, None, None)

        moments = cv2.moments(contour)
        if not moments.get("m00"):
            return ColorTrackResult(False, timestamp, None, area, None, None, None)
        x = float(moments["m10"] / moments["m00"])
        y = float(moments["m01"] / moments["m00"])
        (_, _), radius = cv2.minEnclosingCircle(contour)
        point = TrajectoryPoint(timestamp, x, y)

        velocity = None
        speed = None
        if self._trajectory:
            previous = self._trajectory[-1]
            delta_ms = timestamp - previous.ts_ms
            if delta_ms > 0:
                velocity = (
                    (x - previous.x) * 1000.0 / delta_ms,
                    (y - previous.y) * 1000.0 / delta_ms,
                )
                speed = math.hypot(*velocity)
        self._trajectory.append(point)
        return ColorTrackResult(True, timestamp, point, area, velocity, speed, float(radius))

    def update_frame(self, frame: Any, ts_ms: int | None = None) -> dict[str, Any]:
        """Return marker point, velocity, and detection status as specified."""

        return self.track(frame, ts_ms).as_dict(self._trajectory)

    process_frame = update_frame

    def draw_trajectory(
        self,
        frame: Any,
        *,
        color: tuple[int, int, int] = (0, 255, 255),
        thickness: int = 2,
        copy: bool = False,
    ) -> Any:
        cv2 = self._opencv()
        output = frame.copy() if copy else frame
        points = [(int(point.x), int(point.y)) for point in self._trajectory]
        for previous, current in zip(points, points[1:]):
            cv2.line(output, previous, current, color, int(thickness))
        if points:
            cv2.circle(output, points[-1], 5, color, -1)
        return output


class MultiColorMarkerTracker(ColorMarkerTracker):
    """Track several same-colored markers while preserving their identities."""

    def __init__(self, *args: Any, max_markers: int = 2, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.max_markers = max(1, int(max_markers))
        history_size = self._trajectory.maxlen or 120
        self._trajectories: tuple[deque[TrajectoryPoint], ...] = tuple(
            deque(maxlen=history_size) for _ in range(self.max_markers)
        )

    @property
    def trajectories(self) -> tuple[tuple[TrajectoryPoint, ...], ...]:
        return tuple(tuple(points) for points in self._trajectories)

    def clear(self) -> None:
        super().clear()
        for points in self._trajectories:
            points.clear()

    def _assign_tracks(
        self, candidates: list[tuple[float, float, float, float]]
    ) -> dict[int, int]:
        """Map candidate index to track id using nearest previous positions."""

        active_ids = [
            track_id
            for track_id, points in enumerate(self._trajectories)
            if points
        ]
        assignment: dict[int, int] = {}
        match_count = min(len(candidates), len(active_ids))
        if match_count:
            best: tuple[float, tuple[int, ...], tuple[int, ...]] | None = None
            for candidate_ids in itertools.combinations(range(len(candidates)), match_count):
                for track_ids in itertools.permutations(active_ids, match_count):
                    distance = sum(
                        math.hypot(
                            candidates[candidate_id][0] - self._trajectories[track_id][-1].x,
                            candidates[candidate_id][1] - self._trajectories[track_id][-1].y,
                        )
                        for candidate_id, track_id in zip(candidate_ids, track_ids)
                    )
                    option = (distance, candidate_ids, track_ids)
                    if best is None or option[0] < best[0]:
                        best = option
            assert best is not None
            assignment.update(dict(zip(best[1], best[2])))

        unused_tracks = [
            track_id
            for track_id in range(self.max_markers)
            if track_id not in assignment.values()
        ]
        remaining_candidates = sorted(
            (index for index in range(len(candidates)) if index not in assignment),
            key=lambda index: candidates[index][0],
        )
        assignment.update(dict(zip(remaining_candidates, unused_tracks)))
        return assignment

    def track_many(self, frame: Any, ts_ms: int | None = None) -> MultiColorTrackResult:
        timestamp = self._timestamp(ts_ms)
        image = getattr(frame, "image", frame)
        frame_timestamp = getattr(frame, "ts_ms", None)
        if ts_ms is None and frame_timestamp is not None:
            timestamp = int(frame_timestamp)
        if image is None:
            return MultiColorTrackResult(timestamp, ())

        cv2 = self._opencv()
        mask = self.create_mask(image)
        contour_result = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        contours = sorted(contour_result[-2], key=cv2.contourArea, reverse=True)
        candidates: list[tuple[float, float, float, float]] = []
        for contour in contours:
            area = float(cv2.contourArea(contour))
            if area < self.min_area:
                continue
            moments = cv2.moments(contour)
            if not moments.get("m00"):
                continue
            x = float(moments["m10"] / moments["m00"])
            y = float(moments["m01"] / moments["m00"])
            (_, _), radius = cv2.minEnclosingCircle(contour)
            candidates.append((x, y, area, float(radius)))
            if len(candidates) >= self.max_markers:
                break

        assignment = self._assign_tracks(candidates)
        markers: list[TrackedColorMarker] = []
        for candidate_id, track_id in assignment.items():
            x, y, area, radius = candidates[candidate_id]
            point = TrajectoryPoint(timestamp, x, y)
            previous = self._trajectories[track_id][-1] if self._trajectories[track_id] else None
            velocity = None
            speed = None
            if previous is not None and timestamp > previous.ts_ms:
                delta_ms = timestamp - previous.ts_ms
                velocity = (
                    (x - previous.x) * 1000.0 / delta_ms,
                    (y - previous.y) * 1000.0 / delta_ms,
                )
                speed = math.hypot(*velocity)
            self._trajectories[track_id].append(point)
            markers.append(
                TrackedColorMarker(track_id, point, area, velocity, speed, radius)
            )
        markers.sort(key=lambda marker: marker.track_id)
        return MultiColorTrackResult(timestamp, tuple(markers))

    def draw_trajectories(
        self,
        frame: Any,
        *,
        colors: tuple[tuple[int, int, int], ...] = ((0, 255, 0), (255, 200, 0)),
        thickness: int = 2,
        copy: bool = False,
    ) -> Any:
        cv2 = self._opencv()
        output = frame.copy() if copy else frame
        for track_id, trajectory in enumerate(self._trajectories):
            color = colors[track_id % len(colors)]
            points = [(int(point.x), int(point.y)) for point in trajectory]
            for previous, current in zip(points, points[1:]):
                cv2.line(output, previous, current, color, int(thickness))
        return output


ColorTracker = ColorMarkerTracker
TrajectoryTracker = ColorMarkerTracker


__all__ = [
    "ColorMarkerTracker",
    "ColorTrackResult",
    "ColorTracker",
    "HSVRange",
    "MultiColorMarkerTracker",
    "MultiColorTrackResult",
    "TrackedColorMarker",
    "TrajectoryTracker",
]
