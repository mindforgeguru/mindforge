from app.core.school_time import school_date_label


def test_after_midnight_ist_is_the_next_day():
    assert school_date_label("2026-11-27T20:00:00+00:00") == "28 Nov 2026"
    assert school_date_label("2026-11-27T20:00:00Z") == "28 Nov 2026"


def test_naive_is_treated_as_utc():
    assert school_date_label("2026-11-27T18:29:00") == "27 Nov 2026"
    assert school_date_label("2026-11-27T18:30:00") == "28 Nov 2026"


def test_garbage_is_returned_unchanged():
    assert school_date_label("not a date") == "not a date"
