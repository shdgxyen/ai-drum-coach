from drumcoach.game.scoring import ScoreState, calculate_score_delta


def test_score_formula_applies_penalties_then_combo():
    assert calculate_score_delta(100, 4) == 104
    assert calculate_score_delta(100, 4, posture_grade="FLIP") == 54
    assert calculate_score_delta(100, 4, force_grade="WEAK") == 84
    assert (
        calculate_score_delta(
            100,
            4,
            posture_grade="FLIP",
            force_grade="STRONG",
        )
        == 44
    )


def test_zero_score_does_not_receive_combo_bonus():
    assert calculate_score_delta(0, 18) == 0


def test_combo_increments_on_rhythm_hits_and_miss_resets_it():
    state = ScoreState()

    first = state.apply("PERFECT")
    assert (first.score_delta, first.combo, state.score) == (101, 1, 101)

    second = state.apply("GOOD", posture_grade="FLIP")
    assert (second.score_delta, second.combo, state.score) == (42, 2, 143)
    assert state.counts["FLIP"] == 1

    missed = state.apply("MISS")
    assert (missed.score_delta, missed.combo, state.score) == (0, 0, 143)
    assert state.max_combo == 2

    after_miss = state.apply("OK", force_grade="WEAK")
    assert (after_miss.score_delta, after_miss.combo) == (49, 1)
    assert state.counts["WEAK"] == 1


def test_extra_hit_resets_combo_and_has_its_own_counter():
    state = ScoreState()
    state.apply("PERFECT")
    update = state.apply("EXTRA")
    assert update.combo == 0
    assert update.score_delta == 0
    assert state.counts["EXTRA"] == 1
    assert state.counts["MISS"] == 0


def test_combo_bonus_is_capped_at_twenty():
    state = ScoreState()
    updates = [state.apply("PERFECT") for _ in range(25)]
    assert updates[19].score_delta == 120
    assert updates[24].score_delta == 120
    assert state.combo == state.max_combo == 25


def test_reset_clears_all_session_state():
    state = ScoreState()
    state.apply("GOOD", force_grade="STRONG")
    state.reset()
    assert state.snapshot() == {
        "score": 0,
        "combo": 0,
        "max_combo": 0,
        "counts": {
            "PERFECT": 0,
            "GOOD": 0,
            "OK": 0,
            "MISS": 0,
            "EXTRA": 0,
            "FLIP": 0,
            "WEAK": 0,
            "STRONG": 0,
        },
    }
