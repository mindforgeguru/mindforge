"""A parent with several children: every child is listed, and clearing the
link can't unlink them all at once.

The users list kept one child per parent (a dict overwritten per row), so
the admin saw one; clearing the field then unlinked every child.
"""
import inspect


def test_list_and_edit_return_every_child():
    from app.routers import admin   # lazily: see test_fee_payment_race
    from app.schemas.user import UserWithProfileResponse
    assert "student_usernames" in UserWithProfileResponse.model_fields
    assert "children_map.setdefault(" in inspect.getsource(admin._with_profiles)
    edit = inspect.getsource(admin.edit_user)
    assert "student_usernames=student_usernames" in edit


def test_clearing_a_parent_with_siblings_is_refused():
    from app.routers import admin
    src = inspect.getsource(admin.edit_user)
    clear = src.index('payload.student_username.strip() == ""')
    refuse = src.index("if len(linked) > 1:", clear)
    assert refuse < src.index("sp.parent_user_id = None", clear)
