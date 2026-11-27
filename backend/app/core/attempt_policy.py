"""Pure decision for what a test-attempt call (start / submit) should do.

Extracted so the ordering rule — *an in-progress attempt is always finalized,
never refused because the test window has since closed* — is unit-tested in one
place and shared by both endpoints. Keeping it inline let the expiry guard run
*before* the submission was loaded, so a student who was mid-test when the
window closed got a 410 and their saved answers were never graded (bug J-06).
"""

from typing import Literal

AttemptAction = Literal["result", "grade", "expired", "create"]


def resolve_attempt_action(
    *, has_submission: bool, is_finalized: bool, window_expired: bool
) -> AttemptAction:
    """Decide the action for a /start or /submit call.

    - ``"result"``  — a finalized submission already exists. The attempt is
      over; the caller shows the result (/start) or 409s (/submit).
    - ``"grade"``   — an in-progress submission exists. Finalize and grade the
      answers saved so far (or just sent), marked auto-submitted if the window
      or per-attempt deadline has passed. **This is returned even when the test
      window has expired**, so answers entered before the close are never lost.
    - ``"expired"`` — no submission and the window is closed. The student never
      started; they cannot start or submit now → 410.
    - ``"create"``  — no submission and the window is open. Start a fresh
      attempt (/start) or create a one-shot finalized row (legacy /submit).
    """
    if has_submission:
        return "result" if is_finalized else "grade"
    return "expired" if window_expired else "create"


# A repeat /start this soon after the first, before any answer is saved, is
# the same tap arriving twice (a double tap, or the client's retry after a
# dropped response), not a student who left the test and came back.
START_DEDUP_SECONDS = 10


def is_duplicate_start(*, seconds_since_start: float, has_saved_answers: bool) -> bool:
    """True when a repeat /start should return the in-progress attempt as is.

    Without this, the second of two near-simultaneous starts took the
    "left and came back" path and auto-submitted the attempt with no answers:
    probe on 2026-11-27 finalized a student's only attempt at 0.00, 62 ms
    after it began. Leaving the test still ends it — this only covers a
    repeat inside the first few seconds with nothing saved, which gains a
    student nothing.
    """
    return (not has_saved_answers) and 0 <= seconds_since_start < START_DEDUP_SECONDS


def is_missed(*, auto_submitted: bool, started_at, attempt_expires_at) -> bool:
    """A 0 the expiry sweep created for a student who never opened the test.

    The sweep writes those rows with `started_at == attempt_expires_at` (both
    the test's deadline); a real attempt always starts before it expires. The
    teacher's list labelled them "Auto-submitted", the same as a student who
    left mid-test, so 63 who never opened it looked like 63 who walked out.
    """
    return (
        bool(auto_submitted)
        and started_at is not None
        and attempt_expires_at is not None
        and started_at == attempt_expires_at
    )
