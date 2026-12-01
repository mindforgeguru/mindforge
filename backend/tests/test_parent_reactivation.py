"""Reactivating a student brings back the parent the cascade deactivated, but
not a parent the admin deactivated on purpose."""
import inspect

from app.core.account_state import parent_follows_child_back


def test_no_record_counts_as_an_old_cascade():
    assert parent_follows_child_back(None) is True


def test_cascade_deactivation_is_undone():
    assert parent_follows_child_back(
        ("deactivate_user", {"username": "p", "cascade_from_student": 7})) is True


def test_deliberate_deactivation_is_kept():
    assert parent_follows_child_back(("deactivate_user", {"username": "p"})) is False
    assert parent_follows_child_back(("deactivate_user", None)) is False


def test_last_record_an_activation_means_follow():
    assert parent_follows_child_back(("activate_user", {"username": "p"})) is True


def test_cascade_is_audited_and_reactivation_wired():
    from app.routers import admin
    src = inspect.getsource(admin.set_user_active)
    assert '"cascade_from_student": user.id' in src
    assert "parent_follows_child_back(" in src
