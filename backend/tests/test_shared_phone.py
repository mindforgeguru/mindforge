"""Siblings may share a family phone number (owner's decision, 2026-12-02)."""
import importlib.util
import inspect
from pathlib import Path


def test_sign_up_and_admin_edit_do_not_refuse_a_shared_phone():
    from app.routers import admin, auth
    reg = inspect.getsource(auth.register_user)
    assert "User.phone ==" not in reg
    assert "phone number already exists" not in inspect.getsource(admin.edit_user)


def test_migration_043_drops_the_phone_index():
    path = Path(__file__).resolve().parents[1] / "alembic" / "versions" / "043_shared_phone_numbers.py"
    spec = importlib.util.spec_from_file_location("m043", path)
    src = path.read_text()
    assert "revision = '043'" in src and "down_revision = '042'" in src
    assert 'DROP INDEX IF EXISTS ix_users_school_phone_live' in src
    assert spec is not None
