from pathlib import Path

import pytest

from drumcoach.config import ForceConfig, load_settings
from drumcoach.dataio.schema import HitEvent
from drumcoach.game.chart import Chart, Note, generate_chart, load_chart
from drumcoach.game.session import GameSession, force_grade_from_peak


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_generated_chart_has_32_quarter_notes_by_default():
    chart = generate_chart(bpm=100)
    assert len(chart.notes) == 32
    assert chart.notes[0].time_ms == 0
    assert chart.notes[-1].time_ms == 18_600
    assert [note.accent for note in chart.notes[:5]] == [True, False, False, False, True]


def test_demo_chart_and_settings_yaml_load():
    settings = load_settings(PROJECT_ROOT / "config" / "settings.yaml")
    chart = load_chart(PROJECT_ROOT / "config" / "demo_chart.yaml")
    assert settings.game.note_count == 32
    assert settings.force.weak_threshold == 0.30
    assert chart.bpm == 100
    assert len(chart.notes) == 32


def test_session_matches_nearest_note_and_tracks_public_state():
    session = GameSession(generate_chart(bpm=100, note_count=2))

    first = session.process_hit(
        HitEvent(ts_ms=50, source="keyboard", force_level="normal")
    )
    assert (first.note_id, first.rhythm_grade, first.dt_ms) == (0, "PERFECT", 50)
    assert (session.score, session.combo, session.max_combo) == (101, 1, 1)

    second = session.process_hit(
        HitEvent(ts_ms=500, source="keyboard"),
        force_grade="strong",
        posture_grade="FLIP",
    )
    assert (second.note_id, second.rhythm_grade, second.final_grade) == (
        1,
        "GOOD",
        "FLIP",
    )
    assert second.color == "purple"
    assert second.score_delta == 34  # 80 * .5 * .8 + combo 2
    assert session.finished
    assert len(session.pending_notes) == 0


def test_hit_outside_every_matching_window_is_extra_and_resets_combo():
    session = GameSession(generate_chart(bpm=100, note_count=1))
    session.process_hit(HitEvent(ts_ms=0, source="keyboard", force_level="normal"))
    extra = session.process_hit(HitEvent(ts_ms=500, source="keyboard"))
    assert extra.note_id is None
    assert extra.rhythm_grade == "EXTRA"
    assert extra.final_grade == "MISS"
    assert extra.color == "red"
    assert session.combo == 0
    assert session.score_state.counts["EXTRA"] == 1


def test_miss_expiry_boundary_is_strictly_after_maximum_window():
    session = GameSession(generate_chart(bpm=100, note_count=1))
    assert session.update(180) == []
    misses = session.update(180.001)
    assert len(misses) == 1
    assert misses[0].rhythm_grade == "MISS"
    assert misses[0].hit_ts_ms == 180
    assert misses[0].dt_ms is None
    assert session.finished


def test_late_hit_inside_matching_window_can_still_be_rhythm_miss():
    session = GameSession(generate_chart(bpm=100, note_count=1))
    result = session.process_hit(HitEvent(ts_ms=160, source="keyboard"))
    assert result.note_id == 0
    assert result.rhythm_grade == "MISS"
    assert result.dt_ms == 160
    assert session.score == 0
    assert session.finished


def test_peak_force_boundaries_follow_inclusive_normal_band():
    config = ForceConfig(
        peak_min=0,
        peak_max=100,
        weak_threshold=0.30,
        strong_threshold=0.85,
    )
    assert force_grade_from_peak(29.999, config) == "WEAK"
    assert force_grade_from_peak(30, config) == "NORMAL"
    assert force_grade_from_peak(85, config) == "NORMAL"
    assert force_grade_from_peak(85.001, config) == "STRONG"


def test_reset_and_summary_are_deterministic():
    chart = Chart(name="one", bpm=100, notes=(Note(time_ms=100, note_id=0),))
    session = GameSession(chart)
    session.process_hit(
        HitEvent(ts_ms=100, source="simulator", force_level="weak"),
        posture_grade="FLIP",
    )
    summary = session.summary()
    assert summary["score"] == 41
    assert summary["avg_abs_dt_ms"] == 0.0
    assert summary["counts"]["FLIP"] == 1
    assert summary["counts"]["WEAK"] == 1

    session.reset()
    assert session.score == session.combo == session.max_combo == 0
    assert session.results == ()
    assert not session.finished
