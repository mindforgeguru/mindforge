"""
The teacher's results tell "never opened it" apart from "left mid-test".

Falsified: return auto_submitted from is_missed and a student who left
mid-test is shown as having missed the test.
"""

from datetime import datetime, timedelta, timezone

from app.core.attempt_policy import is_missed

DEADLINE = datetime(2026, 11, 27, 8, 37, tzinfo=timezone.utc)


def test_sweep_zero_is_missed():
    assert is_missed(auto_submitted=True, started_at=DEADLINE, attempt_expires_at=DEADLINE)


def test_left_mid_test_is_not_missed():
    assert not is_missed(auto_submitted=True,
                         started_at=DEADLINE - timedelta(minutes=20),
                         attempt_expires_at=DEADLINE)


def test_normal_submit_is_not_missed():
    assert not is_missed(auto_submitted=False, started_at=DEADLINE, attempt_expires_at=DEADLINE)


def test_old_rows_without_times_are_not_missed():
    assert not is_missed(auto_submitted=True, started_at=None, attempt_expires_at=None)
