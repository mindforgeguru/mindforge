import inspect


def test_reports_list_the_students_of_the_range():
    from app.routers import admin
    src = inspect.getsource(admin._grade_students)
    assert "User.deleted_at > here_from" in src
    assert "User.created_at < school_day_start(end" in src
    for fn in (admin.download_attendance_report, admin.download_marks_report):
        assert "_year_start_moment(" in inspect.getsource(fn)
