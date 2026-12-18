"""Close Year must not reuse the closing year's label (#30)."""

from datetime import date
from pathlib import Path

import pytest

from app.core.year_label import make_year_label, next_year_label, school_year_start


def test_follows_on_from_the_closing_year_within_the_same_calendar_year():
    assert next_year_label("2026-27", 2026, {"2026-27"}) == "2027-28"


def test_never_goes_behind_the_calendar_year():
    # A year closed late (2025-26 still current in 2027) starts at the calendar year.
    assert next_year_label("2025-26", 2027, {"2025-26"}) == "2027-28"


def test_skips_labels_the_school_already_used():
    assert next_year_label("2026-27", 2026, {"2026-27", "2027-28"}) == "2028-29"


def test_no_previous_year_uses_the_calendar_year():
    assert next_year_label(None, 2026, set()) == "2026-27"


def test_unparseable_previous_label_falls_back_to_the_calendar_year():
    assert next_year_label("Term A", 2026, {"Term A"}) == "2026-27"


def test_century_rollover_label():
    assert next_year_label("2098-99", 2026, set()) == "2099-00"


@pytest.mark.parametrize("today,label", [
    (date(2026, 12, 31), "2026-27"),
    (date(2027, 1, 1), "2026-27"),   # was "2027-28", for good
    (date(2027, 3, 31), "2026-27"),
    (date(2027, 4, 1), "2027-28"),
])
def test_a_school_year_runs_april_to_march(today, label):
    assert make_year_label(school_year_start(today)) == label


def test_a_year_closed_late_in_january_is_not_skipped():
    start = school_year_start(date(2027, 1, 15))
    assert next_year_label("2025-26", start, {"2025-26"}) == "2026-27"


def test_closing_in_march_still_moves_on():
    start = school_year_start(date(2027, 3, 20))
    assert next_year_label("2026-27", start, {"2026-27"}) == "2027-28"


def test_no_route_labels_a_year_by_the_calendar_itself():
    app = Path(__file__).resolve().parents[1] / "app"
    for f in ("routers/admin.py", "routers/parent.py", "core/cache.py"):
        src = (app / f).read_text()
        assert "now.year" not in src and "today.month >=" not in src, f
        assert "school_year_start(school_today())" in src, f
