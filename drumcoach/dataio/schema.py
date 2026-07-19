"""Dataclasses shared by sensors, the game session and data loggers.

All ``ts_ms`` fields are milliseconds on a game-relative monotonic timeline.
They are deliberately not wall-clock timestamps.  A logger can add a separate
wall-clock session id without changing these stable event fields.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from math import isfinite
from typing import Any, Dict, Mapping, Optional


def _validate_ts_ms(value: float, field_name: str = "ts_ms") -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{field_name} must be a number")
    if not isfinite(float(value)) or value < 0:
        raise ValueError(f"{field_name} must be a finite, non-negative value")


@dataclass(frozen=True)
class HitEvent:
    """One detected drum hit on the game-relative timeline."""

    ts_ms: float
    source: str
    pad: str = "center"
    peak: Optional[float] = None
    force_level: Optional[str] = None
    raw: Optional[Mapping[str, Any]] = None

    def __post_init__(self) -> None:
        _validate_ts_ms(self.ts_ms)
        if not self.source:
            raise ValueError("source must not be empty")
        if not self.pad:
            raise ValueError("pad must not be empty")
        if self.peak is not None:
            if isinstance(self.peak, bool) or not isinstance(self.peak, (int, float)):
                raise TypeError("peak must be a number or None")
            if not isfinite(float(self.peak)):
                raise ValueError("peak must be finite")

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable shallow representation."""

        result = asdict(self)
        if self.raw is not None:
            result["raw"] = dict(self.raw)
        return result


@dataclass(frozen=True)
class ImuEvent:
    """One IMU sample on the same timeline as :class:`HitEvent`."""

    ts_ms: float
    roll: Optional[float] = None
    pitch: Optional[float] = None
    yaw: Optional[float] = None
    gx: Optional[float] = None
    gy: Optional[float] = None
    gz: Optional[float] = None
    ax: Optional[float] = None
    ay: Optional[float] = None
    az: Optional[float] = None
    raw: Optional[Mapping[str, Any]] = None

    def __post_init__(self) -> None:
        _validate_ts_ms(self.ts_ms)
        for field_name in (
            "roll",
            "pitch",
            "yaw",
            "gx",
            "gy",
            "gz",
            "ax",
            "ay",
            "az",
        ):
            value = getattr(self, field_name)
            if value is not None and (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not isfinite(float(value))
            ):
                raise ValueError(f"{field_name} must be a finite number or None")

    def to_dict(self) -> Dict[str, Any]:
        result = asdict(self)
        if self.raw is not None:
            result["raw"] = dict(self.raw)
        return result


@dataclass(frozen=True)
class JudgementResult:
    """Complete, stable result for a hit, a missed note or an extra hit.

    ``note_id``/``note_ts_ms`` are ``None`` for an extra hit.  For a note that
    expires without a hit, ``hit_ts_ms`` is the point at which its allowed hit
    window closed and ``dt_ms`` is ``None``.
    """

    note_id: Optional[int]
    hit_ts_ms: float
    note_ts_ms: Optional[float]
    dt_ms: Optional[float]
    rhythm_grade: str
    rhythm_score: int
    force_grade: str
    posture_grade: str
    final_grade: str
    color: str
    combo: int
    score_delta: int
    message: str

    def __post_init__(self) -> None:
        _validate_ts_ms(self.hit_ts_ms, "hit_ts_ms")
        if self.note_ts_ms is not None:
            _validate_ts_ms(self.note_ts_ms, "note_ts_ms")
        if self.dt_ms is not None and (
            isinstance(self.dt_ms, bool)
            or not isinstance(self.dt_ms, (int, float))
            or not isfinite(float(self.dt_ms))
        ):
            raise ValueError("dt_ms must be a finite number or None")
        if self.combo < 0:
            raise ValueError("combo must not be negative")
        if self.rhythm_score < 0 or self.score_delta < 0:
            raise ValueError("scores must not be negative")

    def to_dict(self) -> Dict[str, Any]:
        """Return fields in the exact shape expected by JSONL logging."""

        return asdict(self)

