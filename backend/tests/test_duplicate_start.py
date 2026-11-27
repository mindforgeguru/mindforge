"""
A repeat /start inside the first seconds, with nothing saved, is the same tap
twice — it must not end the attempt.

Probe 2026-11-27: ten concurrent starts by one student finalized their only
attempt at 0.00 with no answers, 62 ms after it began (the second start took
the "left and came back" path). Falsified: make is_duplicate_start return
False and the first two tests fail.
"""

from app.core.attempt_policy import START_DEDUP_SECONDS, is_duplicate_start


def test_immediate_repeat_with_nothing_saved_is_a_duplicate():
    assert is_duplicate_start(seconds_since_start=0.06, has_saved_answers=False)


def test_repeat_just_inside_the_window_is_a_duplicate():
    assert is_duplicate_start(seconds_since_start=START_DEDUP_SECONDS - 0.1,
                              has_saved_answers=False)


def test_coming_back_later_still_ends_the_attempt():
    assert not is_duplicate_start(seconds_since_start=START_DEDUP_SECONDS,
                                  has_saved_answers=False)
    assert not is_duplicate_start(seconds_since_start=600, has_saved_answers=False)


def test_once_answers_are_saved_a_repeat_start_ends_the_attempt():
    assert not is_duplicate_start(seconds_since_start=1, has_saved_answers=True)


def test_clock_skew_is_not_a_duplicate():
    assert not is_duplicate_start(seconds_since_start=-5, has_saved_answers=False)
