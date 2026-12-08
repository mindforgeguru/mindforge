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
