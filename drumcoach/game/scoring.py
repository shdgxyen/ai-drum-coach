"""Score, combo and independent issue counters for a training session."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Mapping, Optional

from .judgement import (
    EXTRA,
    GOOD,
    MISS,
    OK,
    PERFECT,
    RHYTHM_SCORES,
    normalize_force_grade,
    normalize_posture_grade,
)


COMBO_GRADES = frozenset({PERFECT, GOOD, OK})


def calculate_score_delta(
    rhythm_score: int,
    combo: int,
    *,
    posture_grade: str = "OK",
    force_grade: str = "NORMAL",
) -> int:
    """Apply posture/force penalties and the capped combo bonus.

    Formula from the specification::

        base * 0.5 when FLIP
        base * 0.8 when WEAK or STRONG
        + min(combo, 20)

    A zero base score never receives a combo bonus.
    """

    if isinstance(rhythm_score, bool) or not isinstance(rhythm_score, (int, float)):
        raise TypeError("rhythm_score must be numeric")
    if rhythm_score < 0:
        raise ValueError("rhythm_score must not be negative")
    if isinstance(combo, bool) or not isinstance(combo, int):
        raise TypeError("combo must be an integer")
    if combo < 0:
        raise ValueError("combo must not be negative")

    posture = normalize_posture_grade(posture_grade)
    force = normalize_force_grade(force_grade)
    if rhythm_score == 0:
        return 0

    adjusted = float(rhythm_score)
    if posture == "FLIP":
        adjusted *= 0.5
    if force in {"WEAK", "STRONG"}:
        adjusted *= 0.8
    adjusted += min(combo, 20)
    return int(round(adjusted))


# Concise compatibility aliases for early callers/tests.
calculate_score = calculate_score_delta
score_hit = calculate_score_delta


@dataclass(frozen=True)
class ScoreUpdate:
    score_delta: int
    score: int
    combo: int
    max_combo: int


def _empty_counts() -> Dict[str, int]:
    return {
        PERFECT: 0,
        GOOD: 0,
        OK: 0,
        MISS: 0,
        EXTRA: 0,
        "FLIP": 0,
        "WEAK": 0,
        "STRONG": 0,
    }


@dataclass
class ScoreState:
    """Mutable aggregate state; one instance belongs to one game session."""

    score: int = 0
    combo: int = 0
    max_combo: int = 0
    counts: Dict[str, int] = field(default_factory=_empty_counts)

    @property
    def total_score(self) -> int:
        return self.score

    def apply(
        self,
        rhythm_grade: str,
        *,
        rhythm_score: Optional[int] = None,
        posture_grade: str = "OK",
        force_grade: str = "NORMAL",
    ) -> ScoreUpdate:
        """Register one judgement and return the updated public counters.

        Combo represents consecutive rhythm hits (Perfect/Good/OK).  A Miss or
        Extra resets it.  Posture and force problems reduce points and get
        independent counters, but do not erase an otherwise on-time rhythm hit.
        """

        rhythm = str(rhythm_grade).strip().upper()
        if rhythm not in RHYTHM_SCORES:
            raise ValueError(f"unsupported rhythm grade: {rhythm_grade!r}")
        posture = normalize_posture_grade(posture_grade)
        force = normalize_force_grade(force_grade)
        base_score = RHYTHM_SCORES[rhythm] if rhythm_score is None else rhythm_score

        if rhythm in COMBO_GRADES:
            self.combo += 1
            self.max_combo = max(self.max_combo, self.combo)
        else:
            self.combo = 0

        delta = calculate_score_delta(
            base_score,
            self.combo,
            posture_grade=posture,
            force_grade=force,
        )
        self.score += delta
        self.counts.setdefault(rhythm, 0)
        self.counts[rhythm] += 1
        if posture == "FLIP":
            self.counts["FLIP"] += 1
        if force in {"WEAK", "STRONG"}:
            self.counts[force] += 1

        return ScoreUpdate(
            score_delta=delta,
            score=self.score,
            combo=self.combo,
            max_combo=self.max_combo,
        )

    register = apply

    def reset(self) -> None:
        self.score = 0
        self.combo = 0
        self.max_combo = 0
        self.counts = _empty_counts()

    def snapshot(self) -> Dict[str, object]:
        return {
            "score": self.score,
            "combo": self.combo,
            "max_combo": self.max_combo,
            "counts": dict(self.counts),
        }


# A readable alternative name for consumers that think of it as the scoreboard.
ScoreTracker = ScoreState


__all__ = [
    "COMBO_GRADES",
    "ScoreState",
    "ScoreTracker",
    "ScoreUpdate",
    "calculate_score",
    "calculate_score_delta",
    "score_hit",
]
