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
