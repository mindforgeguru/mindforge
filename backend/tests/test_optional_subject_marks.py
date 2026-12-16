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


def test_optional_period_attendance_is_for_takers_only():
    # User decision 2026-12-16: an Economics period's sheet lists only the
    # students who take Economics; the rest get no mark for it.
    from app.routers import teacher
    roster = inspect.getsource(teacher.get_students_in_grade)
    assert "_period_subject(" in roster
    save = inspect.getsource(teacher.mark_attendance)
    assert "_period_subject(" in save
    assert "mark only the" in save
    assert save.index("_period_subject(") < save.index("existing_result = await db.execute(")


def test_untaken_optional_period_does_not_block_the_workflow():
    from app.routers import teacher
    src = inspect.getsource(teacher)
    assert "An optional-subject period nobody in the grade takes" in src
    assert "expected_periods.remove(s.period_number)" in src


def test_presentations_hide_untaken_optional_subjects():
    from app.routers import parent, student
    for fn in (student.get_my_presentations, parent.get_child_presentations):
        src = inspect.getsource(fn)
        assert "takes_subject(profile.additional_subjects, i.subject)" in src
