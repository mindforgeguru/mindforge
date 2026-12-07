"""Whether being absent today locks a student's homework status.

A student absent on the day homework is reviewed couldn't bring it in, so they
are locked as not done. But a review can be reopened days later to correct
someone else, and the lock used today's absence: a student already recorded as
done on an earlier day lost the mark and its XP for being absent today.
"""
from datetime import date
from typing import Optional


def locked_absent(absent_today: bool, completed: Optional[bool],
                  marked_on: Optional[date], today: date) -> bool:
    """`completed` / `marked_on` are the recorded status and the school day it
    was recorded, or None when there is none."""
    if not absent_today:
        return False
    done_earlier = bool(completed) and marked_on is not None and marked_on < today
    return not done_earlier


# ── When homework comes up for review ─────────────────────────────────────────
#
# Homework with a due date is reviewed once that date arrives; homework with
# none, from the next school day. The review gate used to take the latest
# homework created before today whatever its due date, so a project due next
# week blocked every teacher in the grade from posting the next day until
# someone recorded who had "finished" it (and absentees were locked as not
# done).

def review_day(model):
    """SQL expression: the school day `model` (Homework) comes up for review
    — its due date, else the school day it was set on (it is reviewed from
    the day after; `reviewable` enforces that)."""
    from sqlalchemy import Date, cast, func
    from app.core.school_time import SCHOOL_TZ
    set_on = cast(func.timezone(SCHOOL_TZ.key, model.created_at), Date)
    return func.coalesce(model.due_date, set_on)


def reviewable(model, today: date):
    """SQL conditions: set before today, and due by today if it has a due
    date. Use with `review_day` ordering to find the homework to review."""
    from sqlalchemy import or_
    from app.core.school_time import school_day_start
    return (
        model.created_at < school_day_start(today),
        or_(model.due_date.is_(None), model.due_date <= today),
    )
