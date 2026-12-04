"""
How long students get to attempt an auto-generated quiz, and when that starts.

Lives here rather than in a router for two reasons. The constant is quoted in a
teacher notification and enforced on the student side, so it needs one home
rather than being imported across routers. And keeping the rule in a module with
no heavy imports means it can be tested without dragging a whole router — and
its transitive stubs — into the test process.
"""

from datetime import datetime, timedelta, timezone
from typing import Optional

# Students get this long once a teacher publishes. Quoted verbatim in the
# "quiz ready to review" notification; change both together or the app tells
# teachers something untrue.
AUTO_TEST_WINDOW_HOURS = 48
# A teacher's own online test: three days, also from publishing (migration 045).
# It used to run from creation, so a draft reviewed for three days reached
# students already closed.
MANUAL_TEST_WINDOW_HOURS = 72


def window_hours(test) -> int:
    return AUTO_TEST_WINDOW_HOURS if getattr(test, "auto_generated", False) \
        else MANUAL_TEST_WINDOW_HOURS


def start_window_on_first_publish(test, now: Optional[datetime] = None) -> None:
    """Give a test its attempt window the first time it is published.

    Auto-quizzes are created unpublished and with no deadline, so a teacher
    reviews the AI's questions before students see them. The window therefore has
    to start at approval rather than at generation — otherwise the teacher's
    thinking time comes out of the students' time, and a quiz approved two days
    late would arrive already expired.

    No-op unless the test is published and has no deadline yet. That guard is
    doing real work in both directions: it stops unpublish/republish from
    extending a window (which would hand one class more time than another, or
    revive a closed quiz), and it leaves alone the expiry a manually-created test
    set for itself.
    """
    if not test.is_published:
        return
    now = now or datetime.now(timezone.utc)
    # When students first saw it: what makes it "new" in the app.
    if getattr(test, "published_at", None) is None and hasattr(test, "published_at"):
        test.published_at = now
    if test.expires_at is not None:
        return
    test.expires_at = now + timedelta(hours=window_hours(test))
