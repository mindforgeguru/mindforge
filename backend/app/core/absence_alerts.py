"""Who gets an absence alert when attendance is saved, and what it says."""
from typing import Iterable


def newly_absent(marked_absent: Iterable[int], already_absent: Iterable[int]) -> list[int]:
    """Students this save made absent.

    The app saves the whole class each time, so correcting one student used to
    alert every other absent student and their parents again.
    """
    before = set(already_absent)
    return [sid for sid in dict.fromkeys(marked_absent) if sid not in before]


def parent_absence_body(username: str | None, date: str, period: str) -> str:
    """Names the child: a parent may have several at the school."""
    who = f"Your child {username}" if username else "Your child"
    return f"{who} was marked absent on {date} (Period {period})."


def no_longer_absent(marked_present: Iterable[int], already_absent: Iterable[int]) -> list[int]:
    """Students this save moved from absent to present.

    They (and their parents) had an "absent" alert; without a follow-up the
    parent kept believing the child missed the period (QA 2026-12-12).
    """
    before = set(already_absent)
    return [sid for sid in dict.fromkeys(marked_present) if sid in before]


def student_correction_body(date: str, period: str) -> str:
    return f"Correction: you were marked present on {date} (Period {period})."


def parent_correction_body(username: str | None, date: str, period: str) -> str:
    who = f"your child {username}" if username else "your child"
    return f"Correction: {who} was marked present on {date} (Period {period})."
