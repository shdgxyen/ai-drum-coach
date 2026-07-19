import pytest

from drumcoach.game.judgement import (
    JudgementWindows,
    final_feedback,
    judge_rhythm,
    judge_timing,
)


@pytest.mark.parametrize("dt_ms", [0, 50, -50])
def test_perfect_window_is_inclusive(dt_ms):
    assert judge_rhythm(dt_ms) == ("PERFECT", 100)


@pytest.mark.parametrize("dt_ms", [50.001, -50.001, 100, -100])
def test_good_window_is_inclusive(dt_ms):
    assert judge_rhythm(dt_ms) == ("GOOD", 80)


@pytest.mark.parametrize("dt_ms", [100.001, -100.001, 150, -150])
def test_ok_window_is_inclusive(dt_ms):
    assert judge_rhythm(dt_ms) == ("OK", 60)


@pytest.mark.parametrize("dt_ms", [150.001, -150.001, 999])
def test_outside_ok_window_is_miss(dt_ms):
    assert judge_rhythm(dt_ms) == ("MISS", 0)


def test_custom_windows_and_grade_only_helper():
    windows = JudgementWindows(perfect_ms=20, good_ms=40, ok_ms=60)
    assert judge_rhythm(-20, windows) == ("PERFECT", 100)
    assert judge_timing(41, perfect_ms=20, good_ms=40, ok_ms=60) == "OK"


def test_multimodal_feedback_priority():
    assert final_feedback("MISS", "WEAK", "FLIP") == ("MISS", "red", "Miss")
    assert final_feedback("GOOD", "WEAK", "FLIP") == (
        "FLIP",
        "purple",
        "Wrist Flip",
    )
    assert final_feedback("PERFECT", "weak", "OK") == (
        "WEAK",
        "blue",
        "Too Weak",
    )
    assert final_feedback("OK", "normal", "OK") == ("OK", "yellow", "OK")


def test_invalid_timing_values_fail_fast():
    with pytest.raises(ValueError):
        judge_rhythm(float("nan"))
    with pytest.raises(ValueError):
        JudgementWindows(perfect_ms=100, good_ms=50, ok_ms=150)
