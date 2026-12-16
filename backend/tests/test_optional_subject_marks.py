"""An optional-subject paper is marked only for students who take it.

The marks sheet listed the whole grade, and the server took a mark for any
student in it, so a student who doesn't take Economics could get an
Economics grade (QA 2026-12-16).
"""
import inspect


def test_marks_save_refuses_non_takers():
    from app.routers import teacher
    src = inspect.getsource(teacher.save_offline_grades)
    assert "takes_subject_clause(StudentProfile.additional_subjects, test.subject)" in src
    assert "can get marks for this test" in src
    # Clearing a stray mark stays allowed: only marked students are checked.
    assert "marked = {e.student_id for e in payload.grades}" in src


def test_roster_filters_by_subject():
    from app.routers import teacher
    src = inspect.getsource(teacher.get_students_in_grade)
    assert "subject: Optional[str]" in src
    assert "takes_subject_clause(StudentProfile.additional_subjects, subject)" in src
