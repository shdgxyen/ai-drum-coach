"""Pure rhythm and multimodal feedback judgement rules."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Dict, Optional, Tuple


PERFECT = "PERFECT"
GOOD = "GOOD"
OK = "OK"
MISS = "MISS"
EXTRA = "EXTRA"

RHYTHM_SCORES: Dict[str, int] = {
    PERFECT: 100,
    GOOD: 80,
    OK: 60,
    MISS: 0,
    EXTRA: 0,
}


@dataclass(frozen=True)
class JudgementWindows:
    """Inclusive absolute timing thresholds, in milliseconds."""

    perfect_ms: float = 50.0
    good_ms: float = 100.0
    ok_ms: float = 150.0

    def __post_init__(self) -> None:
        if not 0 <= self.perfect_ms <= self.good_ms <= self.ok_ms:
            raise ValueError(
                "timing windows must satisfy 0 <= perfect <= good <= ok"
            )
        if not all(
            isfinite(float(value))
            for value in (self.perfect_ms, self.good_ms, self.ok_ms)
        ):
            raise ValueError("timing windows must be finite")


DEFAULT_WINDOWS = JudgementWindows()


def rhythm_grade(
    dt_ms: float,
    windows: JudgementWindows = DEFAULT_WINDOWS,
) -> str:
    """Classify signed timing error using inclusive threshold boundaries.

    The sign is preserved for logging (negative is early, positive is late),
    but the grade is based on ``abs(dt_ms)``.
    """

    if isinstance(dt_ms, bool) or not isinstance(dt_ms, (int, float)):
        raise TypeError("dt_ms must be a number")
    if not isfinite(float(dt_ms)):
        raise ValueError("dt_ms must be finite")
    error_ms = abs(float(dt_ms))
    if error_ms <= windows.perfect_ms:
        return PERFECT
    if error_ms <= windows.good_ms:
        return GOOD
    if error_ms <= windows.ok_ms:
        return OK
    return MISS


def judge_rhythm(
    dt_ms: float,
    windows: JudgementWindows = DEFAULT_WINDOWS,
) -> Tuple[str, int]:
    """Return ``(grade, base_score)`` for a signed timing error."""

    grade = rhythm_grade(dt_ms, windows)
    return grade, RHYTHM_SCORES[grade]


def judge_timing(
    dt_ms: float,
    perfect_ms: float = 50.0,
    good_ms: float = 100.0,
    ok_ms: float = 150.0,
) -> str:
    """Small convenience API for callers that only need the grade string."""

    return rhythm_grade(
        dt_ms,
        JudgementWindows(
            perfect_ms=perfect_ms,
            good_ms=good_ms,
            ok_ms=ok_ms,
        ),
    )


def normalize_force_grade(value: Optional[str]) -> str:
    if value is None:
        return "UNKNOWN"
    normalized = str(value).strip().upper()
    aliases = {
        "TOO WEAK": "WEAK",
        "TOO_WEAK": "WEAK",
        "TOO STRONG": "STRONG",
        "TOO_STRONG": "STRONG",
        "MEDIUM": "NORMAL",
        "OK": "NORMAL",
        "": "UNKNOWN",
    }
    normalized = aliases.get(normalized, normalized)
    if normalized not in {"WEAK", "NORMAL", "STRONG", "UNKNOWN"}:
        raise ValueError(f"unsupported force grade: {value!r}")
    return normalized


def normalize_posture_grade(value: Optional[str]) -> str:
    if value is None:
        return "UNKNOWN"
    normalized = str(value).strip().upper()
    aliases = {
        "NORMAL": "OK",
        "WRIST_FLIP": "FLIP",
        "WRIST FLIP": "FLIP",
        "": "UNKNOWN",
    }
    normalized = aliases.get(normalized, normalized)
    if normalized not in {"OK", "FLIP", "UNKNOWN"}:
        raise ValueError(f"unsupported posture grade: {value!r}")
    return normalized


def final_feedback(
    rhythm: str,
    force: str = "NORMAL",
    posture: str = "OK",
) -> Tuple[str, str, str]:
    """Fuse modalities as ``final_grade, color, message``.

    Priority follows the specification exactly: miss/extra, wrist flip, force
    error, then the rhythm result.
    """

    rhythm = str(rhythm).strip().upper()
    if rhythm not in RHYTHM_SCORES:
        raise ValueError(f"unsupported rhythm grade: {rhythm!r}")
    force = normalize_force_grade(force)
    posture = normalize_posture_grade(posture)

    if rhythm in {MISS, EXTRA}:
        return MISS, "red", "Extra Hit" if rhythm == EXTRA else "Miss"
    if posture == "FLIP":
        return "FLIP", "purple", "Wrist Flip"
    if force == "WEAK":
        return "WEAK", "blue", "Too Weak"
    if force == "STRONG":
        return "STRONG", "orange", "Too Strong"
    if rhythm == PERFECT:
        return PERFECT, "green", "Perfect"
    if rhythm == GOOD:
        return GOOD, "green", "Good"
    return OK, "yellow", "OK"


__all__ = [
    "DEFAULT_WINDOWS",
    "EXTRA",
    "GOOD",
    "JudgementWindows",
    "MISS",
    "OK",
    "PERFECT",
    "RHYTHM_SCORES",
    "final_feedback",
    "judge_rhythm",
    "judge_timing",
    "normalize_force_grade",
    "normalize_posture_grade",
    "rhythm_grade",
]
