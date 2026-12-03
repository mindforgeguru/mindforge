"""Upgrading production (revision 029) must work or stop, never half-start."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V = ROOT / "alembic" / "versions"


def _upgrade(name):
    src = next(V.glob(name)).read_text()
    return src[src.index("def upgrade"):src.index("def downgrade")]


def test_no_migration_requires_unique_phones():
    for f in ("033_*.py", "038_*.py", "043_*.py"):
        body = "\n".join(l for l in _upgrade(f).splitlines() if not l.strip().startswith("#"))
        assert not ("UNIQUE" in body and "phone" in body), f


def test_payment_info_slot_is_per_school_whatever_the_rule_was_called():
    up = _upgrade("035_*.py")
    assert "uq_payment_info_slot" in up and "payment_info_slot_key" in up


def test_failed_migration_stops_startup():
    src = (ROOT / "main.py").read_text()
    i = src.index("Alembic migration failed")
    assert "raise RuntimeError" in src[i:i + 200]


def test_workers_migrate_one_at_a_time():
    src = (ROOT / "alembic" / "env.py").read_text()
    body = src[src.index("def do_run_migrations"):]
    assert body.index("pg_advisory_lock") < body.index("connection.commit()") < body.index("run_migrations()")


def test_044_keeps_finished_attempts():
    assert "NOT s.is_finalized" in _upgrade("044_*.py")
