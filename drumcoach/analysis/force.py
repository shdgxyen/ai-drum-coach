"""Rule-based hit-force normalization and classification."""

from __future__ import annotations

from dataclasses import dataclass
import math
from numbers import Real


FORCE_GRADES = frozenset({"WEAK", "NORMAL", "STRONG", "UNKNOWN"})


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, Real):
        return None
    result = float(value)
    return result if math.isfinite(result) else None


def normalize_peak(
    peak: float | None,
    peak_min: float = 100.0,
    peak_max: float = 3000.0,
    *,
    clamp: bool = True,
) -> float | None:
    """Normalize a raw piezo peak to the calibrated 0..1 range."""

    minimum = _number(peak_min)
    maximum = _number(peak_max)
    if minimum is None or maximum is None or maximum <= minimum:
        raise ValueError("peak_max must be greater than peak_min")
    value = _number(peak)
    if value is None:
        return None
    normalized = (value - minimum) / (maximum - minimum)
    if clamp:
        normalized = min(1.0, max(0.0, normalized))
    return normalized


def classify_force(
    peak: float | None = None,
    peak_min: float = 100.0,
    peak_max: float = 3000.0,
    weak_threshold: float = 0.30,
    strong_threshold: float = 0.85,
    *,
    force_level: str | None = None,
) -> str:
    """Return ``WEAK``, ``NORMAL``, ``STRONG``, or ``UNKNOWN``.

    A keyboard/simulator ``force_level`` is authoritative when supplied.  Raw
    hardware peaks use the configured normalization thresholds.
    """

    if force_level is not None:
        explicit = str(force_level).strip().upper()
        if explicit in {"WEAK", "NORMAL", "STRONG"}:
            return explicit

    weak = _number(weak_threshold)
    strong = _number(strong_threshold)
    if weak is None or strong is None or not (0.0 <= weak <= strong <= 1.0):
        raise ValueError("force thresholds must satisfy 0 <= weak <= strong <= 1")
    normalized = normalize_peak(peak, peak_min, peak_max)
    if normalized is None:
        return "UNKNOWN"
    if normalized < weak:
        return "WEAK"
    if normalized > strong:
        return "STRONG"
    return "NORMAL"


@dataclass(frozen=True, slots=True)
class ForceAnalysis:
    grade: str
    peak: float | None
    normalized_peak: float | None
    message: str


class ForceAnalyzer:
    """Configurable force analyser suitable for dependency injection."""

    def __init__(
        self,
        peak_min: float = 100.0,
        peak_max: float = 3000.0,
        weak_threshold: float = 0.30,
        strong_threshold: float = 0.85,
    ) -> None:
        # Validate the full configuration once.
        normalize_peak(peak_min, peak_min, peak_max)
        if not 0.0 <= float(weak_threshold) <= float(strong_threshold) <= 1.0:
            raise ValueError("force thresholds must satisfy 0 <= weak <= strong <= 1")
        self.peak_min = float(peak_min)
        self.peak_max = float(peak_max)
        self.weak_threshold = float(weak_threshold)
        self.strong_threshold = float(strong_threshold)

    @classmethod
    def from_config(cls, config: dict | None) -> "ForceAnalyzer":
        values = config or {}
        return cls(
            peak_min=values.get("peak_min", 100.0),
            peak_max=values.get("peak_max", 3000.0),
            weak_threshold=values.get("weak_threshold", 0.30),
            strong_threshold=values.get("strong_threshold", 0.85),
        )

    def analyze(
        self,
        peak: object | None = None,
        *,
        force_level: str | None = None,
    ) -> ForceAnalysis:
        """Analyse a raw value or any object exposing ``peak``/``force_level``."""

        if peak is not None and not isinstance(peak, Real):
            force_level = force_level or getattr(peak, "force_level", None)
            peak = getattr(peak, "peak", None)
        numeric_peak = _number(peak)
        normalized = normalize_peak(numeric_peak, self.peak_min, self.peak_max)
        grade = classify_force(
            numeric_peak,
            self.peak_min,
            self.peak_max,
            self.weak_threshold,
            self.strong_threshold,
            force_level=force_level,
        )
        messages = {
            "WEAK": "Too Weak",
            "NORMAL": "Force OK",
            "STRONG": "Too Strong",
            "UNKNOWN": "Force Unknown",
        }
        return ForceAnalysis(grade, numeric_peak, normalized, messages[grade])

    def classify(self, peak: object | None = None, *, force_level: str | None = None) -> str:
        return self.analyze(peak, force_level=force_level).grade


__all__ = [
    "FORCE_GRADES",
    "ForceAnalysis",
    "ForceAnalyzer",
    "classify_force",
    "normalize_peak",
]
