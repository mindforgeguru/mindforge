"""Marks saved from the offline Grades tab earn test XP.

The app saves offline marks through the bulk route, which never awarded XP:
an 80% offline paper gave nothing while the same score online gave 50. A
corrected or cleared mark must also take back what the earlier mark paid.
"""
import inspect


def _src():
    from app.routers import teacher
    return inspect.getsource(teacher.save_offline_grades)


def test_bulk_offline_grades_award_test_xp():
    src = _src()
    assert "xp_for_test_score" in src
    assert "award_xp" in src
    assert 'reference_id=f"test:{test_id}"' in src


def test_bulk_offline_grades_revoke_before_reaward():
    src = _src()
    # Resaving or clearing takes back the old award first, so a 95% then
    # 100% entry doesn't pay 80 + 120.
    assert "revoke_xp" in src
    assert src.index("revoke_xp") < src.index("award_xp")
    assert "TEST_PERFECT" in src and "TEST_SCORE" in src


def test_saves_of_one_test_run_one_at_a_time():
    # Four simultaneous saves of one mark left 2-3 grade rows for one
    # student (each deleted, then all inserted), counted twice in averages.
    src = _src()
    head = src[: src.index("_require_test_owner")]
    assert ".with_for_update()" in head


def test_no_orm_reads_after_the_xp_calls():
    # award_xp rolls back on a racing duplicate, expiring loaded rows; reading
    # test.school_id or refreshing a grade after it raised MissingGreenlet (500).
    src = _src()
    tail = src[src.index("award_xp"):]
    assert "test.school_id" not in tail and "test.subject" not in tail
    assert "db.refresh(grade_obj)" not in src


def test_single_mark_route_is_serialised_and_safe_after_xp():
    # POST /teacher/grades, four at once for one test: four marks and 500s.
    from app.routers import teacher
    src = inspect.getsource(teacher.create_grade)
    assert ".with_for_update()" in src
    # The earlier award is taken back only after the replacement is committed,
    # since revoke_xp commits (and would release the lock) in the middle.
    assert src.index("db.add(grade_obj)") < src.index("revoke_xp")
    # The reply is built before the XP calls, whose rollback expires rows.
    assert "return grade_obj" not in src
