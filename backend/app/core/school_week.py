"""Which days of the week a school teaches.

Saturday is always a school day. Sunday is one only when the admin turns on
"Sunday classes" (`timetable_configs.enable_weekends`, the column's old name).
The switch used to be saved and never read, so teachers could add Sunday
periods whatever it said.
"""
from datetime import date
from typing import Optional

SUNDAY_OFF = "Sunday is a day off at this school. The admin can turn on Sunday classes in Timetable Configuration."


def sunday_classes(config) -> bool:
    """The school's setting; a school that never saved one has Sunday off,
    which is what the admin's screen shows it."""
    return bool(config.enable_weekends) if config is not None else False


def refuse_sunday(slot_date: date, *, sunday_on: bool, is_holiday: bool,
                  already_there: bool) -> Optional[str]:
    """The reason a period can't be saved on this day, or None.

    Only a *new* teaching period is refused: a Sunday period saved before the
    switch was enforced can still be edited or removed, and marking a day off
    is never refused.
    """
    if slot_date.isoweekday() != 7 or sunday_on or is_holiday or already_there:
        return None
    return SUNDAY_OFF
