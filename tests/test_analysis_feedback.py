from __future__ import annotations

import pytest

from drumcoach.analysis.force import ForceAnalyzer, classify_force, normalize_peak
from drumcoach.analysis.fusion import fuse_feedback
from drumcoach.analysis.posture import PostureAnalyzer, analyze_posture
from drumcoach.dataio.schema import HitEvent, ImuEvent
from drumcoach.feedback.colors import color_for_grade, rgb_for_color
from drumcoach.feedback.led import LedCommand, NullLEDController


def test_force_threshold_boundaries_match_spec() -> None:
    # Defaults: range 100..3000, 0.30 -> 970 and 0.85 -> 2565.
    assert classify_force(969) == "WEAK"
    assert classify_force(970) == "NORMAL"
    assert classify_force(2565) == "NORMAL"
    assert classify_force(2566) == "STRONG"
    assert classify_force(None) == "UNKNOWN"
    assert normalize_peak(100) == 0.0
    assert normalize_peak(3000) == 1.0


def test_keyboard_force_label_is_authoritative() -> None:
    analyzer = ForceAnalyzer()
    hit = HitEvent(
        ts_ms=10,
        source="keyboard",
        peak=None,
        force_level="strong",
    )
    result = analyzer.analyze(hit)

    assert result.grade == "STRONG"
    assert result.normalized_peak is None


def test_posture_roll_delta_and_angle_wrap() -> None:
    flip = analyze_posture(
        [ImuEvent(ts_ms=900, roll=0), ImuEvent(ts_ms=1000, roll=30)],
        1000,
    )
    wrapped = analyze_posture(
        [ImuEvent(ts_ms=900, roll=170), ImuEvent(ts_ms=1000, roll=-170)],
        1000,
    )

    assert flip.grade == "FLIP"
    assert flip.roll_delta_deg == pytest.approx(30)
    assert wrapped.grade == "OK"
    assert wrapped.roll_delta_deg == pytest.approx(20)


def test_posture_analyzer_waits_for_after_hit_window() -> None:
    analyzer = PostureAnalyzer(window_before_ms=300, window_after_ms=100)
    analyzer.add_imu(ImuEvent(ts_ms=900, roll=0, gx=5))

    assert analyzer.submit_hit(1000, token="beat-4") is None
    assert analyzer.pending_count == 1
    assert analyzer.poll_ready(now_ms=1099) == []

    analyzer.add_imu(ImuEvent(ts_ms=1100, roll=40, gx=90))
    ready = analyzer.poll_ready()

    assert len(ready) == 1
    assert ready[0].token == "beat-4"
    assert ready[0].grade == "FLIP"
    assert ready[0].analysis.sample_count == 2


def test_simulated_posture_resolves_immediately() -> None:
    analyzer = PostureAnalyzer()
    hit = HitEvent(
        ts_ms=100,
        source="keyboard",
        raw={"simulated_flip": True},
    )

    result = analyzer.submit_hit(hit)

    assert result is not None
    assert result.grade == "FLIP"
    assert analyzer.pending_count == 0


@pytest.mark.parametrize(
    ("rhythm", "force", "posture", "grade", "color"),
    [
        ("MISS", "STRONG", "FLIP", "MISS", "red"),
        ("PERFECT", "STRONG", "FLIP", "FLIP", "purple"),
        ("PERFECT", "WEAK", "OK", "WEAK", "blue"),
        ("GOOD", "STRONG", "OK", "STRONG", "orange"),
        ("OK", "NORMAL", "OK", "OK", "yellow"),
        ("PERFECT", "NORMAL", "OK", "PERFECT", "green"),
    ],
)
def test_fusion_priority(
    rhythm: str, force: str, posture: str, grade: str, color: str
) -> None:
    result = fuse_feedback(rhythm, force, posture)
    assert (result.final_grade, result.color) == (grade, color)


def test_colors_and_null_led_protocol() -> None:
    assert color_for_grade("GOOD", combo=10, rainbow_threshold=10) == "rainbow"
    assert color_for_grade("FLIP", combo=10, rainbow_threshold=10) == "purple"
    assert rgb_for_color("green") == (46, 204, 113)

    led = NullLEDController()
    assert led.send(LedCommand("purple", "pulse", 300, "flip")) is True
    assert led.last_command is not None
    assert led.last_command.as_dict() == {
        "cmd": "led",
        "color": "purple",
        "effect": "pulse",
        "duration_ms": 300,
        "reason": "flip",
    }
