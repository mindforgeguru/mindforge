"""The review carries auto_submitted: after a 409 (a submit whose reply was
lost) the app shows the stored result from it, and must not call a student's
own submit "Time Up!"."""
import inspect


def test_review_returns_auto_submitted():
    from app.routers import student
    src = inspect.getsource(student.get_test_review)
    assert '"auto_submitted": bool(submission.auto_submitted)' in src
