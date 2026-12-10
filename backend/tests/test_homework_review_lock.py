"""A later absence must not undo homework already recorded as done."""
import inspect
from datetime import date

import pytest
from pydantic import ValidationError

from app.core.homework_review import locked_absent

TODAY, EARLIER = date(2026, 12, 2), date(2026, 12, 1)


@pytest.mark.parametrize("absent, completed, marked_on, locked", [
    (False, None, None, False),
    (True, None, None, True),          # absent on review day
    (True, True, EARLIER, False),      # done earlier: kept, still editable
    (True, False, EARLIER, True),      # not done earlier: still can't hand in
    (True, True, TODAY, True),         # ticked today, then marked absent today
])
def test_lock(absent, completed, marked_on, locked):
    assert locked_absent(absent, completed, marked_on, TODAY) is locked


def test_resaving_does_not_restamp_unchanged_rows():
    from app.routers import teacher
    src = inspect.getsource(teacher.upsert_homework_completions)
    assert src.index("if completed == was_complete") < src.index(".marked_by = ")


def test_teacher_list_is_this_year_and_marker_checks_grade():
    from app.routers import teacher
    from app.schemas.homework import NoHomeworkCreate
    assert "year_started_at(" in inspect.getsource(teacher.list_teacher_homework)
    assert "require_grade_offered(" in inspect.getsource(teacher.mark_no_homework)
    with pytest.raises(ValidationError):
        NoHomeworkCreate(grade=99)


def test_status_screen_is_told_which_homework():
    # The screen had only an id: with two assignments for one grade the
    # teacher couldn't tell which they were marking (2026-12-10).
    from app.routers import teacher
    from app.schemas.homework import HomeworkCompletionsResponse
    fields = HomeworkCompletionsResponse.model_fields
    assert "subject" in fields and "title" in fields
    src = inspect.getsource(teacher._build_completions_response)
    assert "subject=hw.subject" in src and "title=hw.title" in src
