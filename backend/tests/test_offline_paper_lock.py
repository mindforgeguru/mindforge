"""
An offline test's questions are locked once a mark is saved.

Offline marks are Grade rows, not submissions, so the "students have started"
lock never applied. A teacher could cut a marked 50-mark paper to 20: the
test said 20 marks, qay_stu's mark stayed 45/50, and saving the sheet again
was refused ("marks_obtained must be between 0 and 20.0") until the earlier
mark was lowered (local stack, 7 Dec 2026).
"""

import inspect


def test_marked_offline_test_cannot_change_its_questions():
    from app.routers import teacher
    src = inspect.getsource(teacher.update_test_questions)
    assert "Grade.test_id == test.id" in src
    assert "Marks have already been entered" in src


def test_the_app_is_told_which_papers_are_locked():
    # Otherwise the editor offered edits and refused only at Save.
    from app.routers import teacher
    from app.schemas.test import TestResponse
    assert "questions_locked" in TestResponse.model_fields
    for fn in (teacher.get_tests, teacher.get_test):
        assert "_tests_with_locked_questions(" in inspect.getsource(fn), fn.__name__
    src = inspect.getsource(teacher._tests_with_locked_questions)
    assert "TestSubmission.test_id" in src and "Grade.test_id" in src
