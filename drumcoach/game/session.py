"""Deterministic game-session orchestration on a monotonic relative clock."""

from __future__ import annotations

from dataclasses import dataclass, field
from statistics import fmean
from time import perf_counter
from typing import Dict, Iterable, List, Optional, Set, Tuple

from drumcoach.config import ForceConfig, GameConfig, Settings
from drumcoach.dataio.schema import HitEvent, JudgementResult

from .chart import Chart, Note
from .judgement import (
    EXTRA,
    MISS,
    RHYTHM_SCORES,
    JudgementWindows,
    final_feedback,
    judge_rhythm,
    normalize_force_grade,
    normalize_posture_grade,
)
from .scoring import ScoreState


@dataclass
class GameClock:
    """Small ``perf_counter`` clock returning milliseconds since reset."""

    _origin_s: float = field(default_factory=perf_counter)

    def now_ms(self) -> float:
        return (perf_counter() - self._origin_s) * 1000.0

    elapsed_ms = now_ms

    def reset(self) -> None:
        self._origin_s = perf_counter()


def force_grade_from_peak(peak: Optional[float], config: ForceConfig) -> str:
    """Classify a raw peak using the inclusive normal band from the spec."""

    if peak is None:
        return "UNKNOWN"
    peak_norm = (float(peak) - config.peak_min) / (
        config.peak_max - config.peak_min
    )
    if peak_norm < config.weak_threshold:
        return "WEAK"
    if peak_norm > config.strong_threshold:
        return "STRONG"
    return "NORMAL"


class GameSession:
    """Own note matching, misses/extras, combo, score and round summary.

    The session never reads wall-clock time.  Callers pass game-relative
    monotonic milliseconds through :meth:`process_hit` and :meth:`update`,
    which makes both the UI and tests deterministic.  :class:`GameClock` is a
    convenience for UI callers that need such a timeline.
    """

    def __init__(
        self,
        chart: Chart,
        settings: Settings | GameConfig | None = None,
        *,
        game_config: GameConfig | None = None,
        force_config: ForceConfig | None = None,
        windows: JudgementWindows | None = None,
        max_hit_window_ms: float | None = None,
    ) -> None:
        if not isinstance(chart, Chart):
            raise TypeError("chart must be a Chart")
        if isinstance(settings, GameConfig):
            if game_config is not None:
                raise ValueError("game config was provided twice")
            game_config = settings
            settings = None
        if settings is not None and not isinstance(settings, Settings):
            raise TypeError("settings must be Settings, GameConfig, or None")
        if settings is not None and game_config is not None:
            raise ValueError("pass either settings or game_config, not both")

        base_settings = settings or Settings()
        self.chart = chart
        self.game_config = game_config or base_settings.game
        self.force_config = force_config or base_settings.force
        self.feedback_config = base_settings.feedback
        self.windows = windows or JudgementWindows(
            perfect_ms=self.game_config.perfect_ms,
            good_ms=self.game_config.good_ms,
            ok_ms=self.game_config.ok_ms,
        )
        self.max_hit_window_ms = float(
            self.game_config.max_hit_window_ms
            if max_hit_window_ms is None
            else max_hit_window_ms
        )
        if self.max_hit_window_ms < self.windows.ok_ms:
            raise ValueError("max_hit_window_ms must be at least the OK window")

        self.score_state = ScoreState()
        self._judged_note_ids: Set[int] = set()
        self._results: List[JudgementResult] = []
        self._current_time_ms = 0.0

    @property
    def notes(self) -> Tuple[Note, ...]:
        return self.chart.notes

    @property
    def score(self) -> int:
        return self.score_state.score

    @property
    def combo(self) -> int:
        return self.score_state.combo

    @property
    def max_combo(self) -> int:
        return self.score_state.max_combo

    @property
    def current_time_ms(self) -> float:
        return self._current_time_ms

    @property
    def results(self) -> Tuple[JudgementResult, ...]:
        return tuple(self._results)

    @property
    def pending_notes(self) -> Tuple[Note, ...]:
        return tuple(
            note
            for note in self.chart.notes
            if note.note_id not in self._judged_note_ids
        )

    @property
    def finished(self) -> bool:
        return len(self._judged_note_ids) == len(self.chart.notes)

    def is_note_judged(self, note_id: int) -> bool:
        return note_id in self._judged_note_ids

    def _configured_color(self, final_grade: str, fallback: str) -> str:
        return self.feedback_config.colors.get(final_grade.lower(), fallback)

    def _append_result(
        self,
        *,
        note_id: Optional[int],
        hit_ts_ms: float,
        note_ts_ms: Optional[float],
        dt_ms: Optional[float],
        rhythm_grade: str,
        rhythm_score: int,
        force_grade: str,
        posture_grade: str,
    ) -> JudgementResult:
        force = normalize_force_grade(force_grade)
        posture = normalize_posture_grade(posture_grade)
        final_grade, default_color, message = final_feedback(
            rhythm_grade,
            force,
            posture,
        )
        score_update = self.score_state.apply(
            rhythm_grade,
            rhythm_score=rhythm_score,
            force_grade=force,
            posture_grade=posture,
        )
        result = JudgementResult(
            note_id=note_id,
            hit_ts_ms=hit_ts_ms,
            note_ts_ms=note_ts_ms,
            dt_ms=dt_ms,
            rhythm_grade=rhythm_grade,
            rhythm_score=rhythm_score,
            force_grade=force,
            posture_grade=posture,
            final_grade=final_grade,
            color=self._configured_color(final_grade, default_color),
            combo=score_update.combo,
            score_delta=score_update.score_delta,
            message=message,
        )
        self._results.append(result)
        return result

    def _expire_note(self, note: Note, expiry_ts_ms: float) -> JudgementResult:
        self._judged_note_ids.add(note.note_id)
        return self._append_result(
            note_id=note.note_id,
            hit_ts_ms=expiry_ts_ms,
            note_ts_ms=note.time_ms,
            dt_ms=None,
            rhythm_grade=MISS,
            rhythm_score=0,
            force_grade="UNKNOWN",
            posture_grade="UNKNOWN",
        )

    def update(self, now_ms: float) -> List[JudgementResult]:
        """Expire every note whose maximum hit window has passed.

        Exactly ``note_time + max_hit_window_ms`` is still inside the inclusive
        matching window; a miss is emitted only after that boundary.
        """

        if isinstance(now_ms, bool) or not isinstance(now_ms, (int, float)):
            raise TypeError("now_ms must be a number")
        if now_ms < 0:
            raise ValueError("now_ms must not be negative")
        self._current_time_ms = max(self._current_time_ms, float(now_ms))
        expired: List[JudgementResult] = []
        for note in self.chart.notes:
            if note.note_id in self._judged_note_ids:
                continue
            expiry_ts = note.time_ms + self.max_hit_window_ms
            if self._current_time_ms > expiry_ts:
                expired.append(self._expire_note(note, expiry_ts))
        return expired

    def _matching_note(self, event: HitEvent) -> Optional[Note]:
        candidates = (
            note
            for note in self.chart.notes
            if note.note_id not in self._judged_note_ids
            and note.lane == event.pad
            and abs(event.ts_ms - note.time_ms) <= self.max_hit_window_ms
        )
        return min(
            candidates,
            key=lambda note: (abs(event.ts_ms - note.time_ms), note.time_ms),
            default=None,
        )

    def process_hit(
        self,
        event: HitEvent,
        *,
        force_grade: str | None = None,
        posture_grade: str = "OK",
    ) -> JudgementResult:
        """Match and score one hit, or register it as ``EXTRA``.

        ``force_grade`` overrides the event's simulated ``force_level``.  If
        neither is supplied, a raw ``peak`` is classified through ForceConfig.
        """

        if not isinstance(event, HitEvent):
            raise TypeError("event must be a HitEvent")
        self.update(event.ts_ms)
        force = normalize_force_grade(
            force_grade
            if force_grade is not None
            else (
                event.force_level
                if event.force_level is not None
                else force_grade_from_peak(event.peak, self.force_config)
            )
        )
        posture = normalize_posture_grade(posture_grade)
        note = self._matching_note(event)
        if note is None:
            return self._append_result(
                note_id=None,
                hit_ts_ms=event.ts_ms,
                note_ts_ms=None,
                dt_ms=None,
                rhythm_grade=EXTRA,
                rhythm_score=0,
                force_grade=force,
                posture_grade=posture,
            )

        self._judged_note_ids.add(note.note_id)
        dt_ms = float(event.ts_ms - note.time_ms)
        rhythm, base_score = judge_rhythm(dt_ms, self.windows)
        return self._append_result(
            note_id=note.note_id,
            hit_ts_ms=event.ts_ms,
            note_ts_ms=note.time_ms,
            dt_ms=dt_ms,
            rhythm_grade=rhythm,
            rhythm_score=base_score,
            force_grade=force,
            posture_grade=posture,
        )

    def finalize(self, at_ms: float | None = None) -> List[JudgementResult]:
        """Mark all remaining notes Miss, useful when the UI stops a round."""

        if at_ms is not None:
            self.update(at_ms)
        emitted: List[JudgementResult] = []
        for note in self.pending_notes:
            expiry_ts = note.time_ms + self.max_hit_window_ms
            emitted.append(
                self._expire_note(note, max(self._current_time_ms, expiry_ts))
            )
        return emitted

    def reset(self) -> None:
        self.score_state.reset()
        self._judged_note_ids.clear()
        self._results.clear()
        self._current_time_ms = 0.0

    def summary(self) -> Dict[str, object]:
        timed_errors = [
            abs(float(result.dt_ms))
            for result in self._results
            if result.note_id is not None and result.dt_ms is not None
        ]
        suggestions: List[str] = []
        flip_beats = [
            result.note_id + 1
            for result in self._results
            if result.note_id is not None and result.posture_grade == "FLIP"
        ]
        if flip_beats:
            suggestions.append(
                "Wrist flip on beat(s): " + ", ".join(map(str, flip_beats))
            )
        if self.score_state.counts["WEAK"]:
            suggestions.append("Some hits were too weak; keep force more consistent.")
        if self.score_state.counts["STRONG"]:
            suggestions.append("Some hits were too strong; relax the stroke.")

        return {
            "score": self.score,
            "max_combo": self.max_combo,
            "counts": dict(self.score_state.counts),
            "avg_abs_dt_ms": round(fmean(timed_errors), 3)
            if timed_errors
            else None,
            "suggestions": suggestions,
            "finished": self.finished,
        }


Session = GameSession


__all__ = [
    "GameClock",
    "GameSession",
    "Session",
    "force_grade_from_peak",
]
