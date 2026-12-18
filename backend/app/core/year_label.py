"""Academic-year labels ("2026-27")."""

from datetime import date
from typing import Optional

# School years run April to March (ICSE and CBSE).
YEAR_START_MONTH = 4


def make_year_label(year: int) -> str:
    """Generate label like '2025-26' from a start year."""
    return f"{year}-{str(year + 1)[-2:]}"


def school_year_start(today: date) -> int:
    """The calendar year the school year containing `today` began in.

    Labels used the plain calendar year, so a school set up in January 2027,
    mid 2026-27, was named "2027-28". Labels can't be edited and fees are
    stored under them, so it stayed a year ahead for good (2026-12-18).
    """
    return today.year if today.month >= YEAR_START_MONTH else today.year - 1


def next_year_label(previous_label: Optional[str], now_year: int, used: set[str]) -> str:
    """Label for the year that follows `previous_label`.

    Naming the new year after the calendar year reused the label whenever a
    year was closed inside the year it started in — two "2026-27"s (#30). The
    label is also the key fee structures are stored under, so the new year
    silently inherited the old one's fees. Follow on from the closing year
    (2026-27 → 2027-28), never go behind the school year we are in (`now_year`,
    from `school_year_start`), and skip any label the school has already used.
    """
    start = now_year
    if previous_label:
        try:
            start = max(start, int(previous_label.split("-")[0]) + 1)
        except ValueError:
            pass
    while make_year_label(start) in used:
        start += 1
    return make_year_label(start)
