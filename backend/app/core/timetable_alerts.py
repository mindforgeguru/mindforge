"""The push sent when a day's timetable is first entered.

Marking a holiday replaces the day with a holiday in period 1, so families were
told "The timetable for Grade 8 on … has been published" for a day off, and
filling in a past day announced it too.
"""
from datetime import date
from typing import Optional, Tuple


def timetable_alert(grade: int, day: date, today: date, is_holiday: bool,
                    reason: Optional[str] = None) -> Optional[Tuple[str, str]]:
    """(title, body), or None when there is nothing to announce."""
    if day < today:
        return None
    if is_holiday:
        reason = (reason or "").strip()
        return ("Holiday", f"{day} is a holiday for Grade {grade}"
                           + (f": {reason}" if reason else "."))
    return ("Timetable Ready",
            f"The timetable for Grade {grade} on {day} has been published.")
