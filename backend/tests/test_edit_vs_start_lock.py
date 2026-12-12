"""A question edit and a student's start can't interleave.

QA 2026-12-12: both read "no attempt yet" and both succeeded (10 of 10 races):
the student was shown the old questions and graded against the new key. The
edit now takes the test row FOR UPDATE; start and submit take it FOR SHARE.
"""

import inspect

from app.routers import student, teacher


def test_edit_locks_the_test_row_for_update():
    src = inspect.getsource(teacher.update_test_questions)
    assert ".with_for_update()" in src
    assert src.index(".with_for_update()") < src.index("TestSubmission")


def test_start_and_submit_take_a_share_lock():
    for fn in (student.start_test_attempt, student.submit_test):
        src = inspect.getsource(fn)
        assert ".with_for_update(read=True)" in src, fn.__name__
