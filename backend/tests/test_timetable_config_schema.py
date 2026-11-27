"""
Timetable config period times are validated (they used to be list[Any]).

Falsified: revert period_times to list[Any] and the "junk" case is accepted,
after which every student timetable in the school returned 500.
"""

import pytest
from pydantic import ValidationError

from app.schemas.timetable import TimetableConfigCreate


def _cfg(times, n=3):
    return TimetableConfigCreate(periods_per_day=n, period_times=times)


def test_normal_day_is_accepted():
    c = _cfg([{"period": 1, "start": "09:00", "end": "09:45"},
              {"period": 2, "start": "09:45", "end": "10:30"}])
    assert [p.period for p in c.period_times] == [1, 2]


@pytest.mark.parametrize("times", [
    ["junk"],
    [{"period": 1, "start": "09:00"}],
    [{"period": 1, "start": "9am", "end": "10:00"}],
    [{"period": 1, "start": "10:00", "end": "09:00"}],
    [{"period": 4, "start": "09:00", "end": "09:45"}],
    [{"period": 1, "start": "09:00", "end": "09:45"}, {"period": 1, "start": "10:00", "end": "10:45"}],
    [{"period": 1, "start": "09:00", "end": "10:00"}, {"period": 2, "start": "09:30", "end": "10:15"}],
])
def test_bad_period_times_are_refused(times):
    with pytest.raises(ValidationError):
        _cfg(times)


def test_no_times_is_fine():
    assert _cfg(None).period_times is None
