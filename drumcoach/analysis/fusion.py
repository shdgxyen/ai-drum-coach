"""Fuse rhythm, force, and posture grades into one feedback result."""

from __future__ import annotations

from dataclasses import dataclass

from drumcoach.feedback.colors import color_for_grade


@dataclass(frozen=True, slots=True)
class FusionResult:
    final_grade: str
    color: str
    message: str
    reason: str


def _grade(value: object, default: str = "UNKNOWN") -> str:
    candidate = getattr(value, "grade", value)
    if candidate is None:
        return default
    return str(candidate).strip().upper() or default


def fuse_feedback(
    rhythm_grade: object,
    force_grade: object = "UNKNOWN",
    posture_grade: object = "UNKNOWN",
    *,
    combo: int = 0,
    combo_rainbow_threshold: int | None = None,
) -> FusionResult:
    """Apply ``Miss > Flip > Force > OK > Good > Perfect`` priority."""

    rhythm = _grade(rhythm_grade)
    force = _grade(force_grade)
    posture = _grade(posture_grade)

    if rhythm in {"MISS", "EXTRA"}:
        final, message, reason = "MISS", "Miss", "rhythm"
    elif posture == "FLIP":
        final, message, reason = "FLIP", "Wrist Flip", "posture"
    elif force == "WEAK":
        final, message, reason = "WEAK", "Too Weak", "force"
    elif force == "STRONG":
        final, message, reason = "STRONG", "Too Strong", "force"
    elif rhythm == "OK":
        final, message, reason = "OK", "OK - Watch Your Form", "rhythm"
    elif rhythm == "GOOD":
        final, message, reason = "GOOD", "Good", "rhythm"
    elif rhythm == "PERFECT":
        final, message, reason = "PERFECT", "Perfect", "rhythm"
    else:
        final, message, reason = "OK", "Keep Going", "unknown"

    color = color_for_grade(
        final,
        combo=max(0, int(combo)),
        rainbow_threshold=combo_rainbow_threshold,
    )
    return FusionResult(final, color, message, reason)


fuse_results = fuse_feedback


class FusionAnalyzer:
    def __init__(self, combo_rainbow_threshold: int | None = None) -> None:
        self.combo_rainbow_threshold = combo_rainbow_threshold

    def analyze(
        self,
        rhythm_grade: object,
        force_grade: object = "UNKNOWN",
        posture_grade: object = "UNKNOWN",
        *,
        combo: int = 0,
    ) -> FusionResult:
        return fuse_feedback(
            rhythm_grade,
            force_grade,
            posture_grade,
            combo=combo,
            combo_rainbow_threshold=self.combo_rainbow_threshold,
        )


__all__ = ["FusionAnalyzer", "FusionResult", "fuse_feedback", "fuse_results"]
