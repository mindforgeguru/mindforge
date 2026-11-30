from pydantic import BaseModel

from app.schemas.bounds import OptionalSubject, Subject
from app.schemas.grade import GradeCreate
from app.schemas.homework import HomeworkCreate


class _M(BaseModel):
    s: Subject(100)


class _O(BaseModel):
    s: OptionalSubject(100) = ""


def test_known_subjects_get_the_app_spelling():
    assert _M(s=" maths ").s == "Mathematics"
    assert _M(s="physics").s == "Physics"
    assert _M(s="ECONOMICS").s == "Economics"


def test_unknown_subjects_are_kept_as_typed():
    assert _M(s=" Hindi ").s == "Hindi"
    assert _O(s="Library").s == "Library"
    assert _O(s="").s == ""


def test_used_by_homework_and_marks():
    hw = HomeworkCreate(grade=8, subject="maths", title="t")
    assert hw.subject == "Mathematics"
    g = GradeCreate(student_id=1, subject="physics", chapter="c",
                    marks_obtained=1, max_marks=10)
    assert g.subject == "Physics"
