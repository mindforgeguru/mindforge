import inspect


def test_reports_list_the_students_of_the_range():
    from app.routers import admin
    src = inspect.getsource(admin._grade_students)
    assert "User.deleted_at > here_from" in src
    assert "User.created_at < school_day_start(end" in src
    for fn in (admin.download_attendance_report, admin.download_marks_report):
        assert "_year_start_moment(" in inspect.getsource(fn)


def test_attendance_report_counts_each_listed_students_periods():
    # It counted only rows tagged with the report's grade. A student the admin
    # moved from Grade 8 to 9 then had their Grade 8 periods in neither report,
    # while their own percentage still counted them (local stack, 7 Dec 2026:
    # 3 present periods, report row 0 / 0 "—"). The marks report already
    # selects by student.
    from app.routers import admin
    src = inspect.getsource(admin.download_attendance_report)
    assert "Attendance.student_id.in_(" in src
    assert "Attendance.grade == grade" not in src
