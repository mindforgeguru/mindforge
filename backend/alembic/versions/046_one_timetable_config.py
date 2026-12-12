"""One timetable configuration per school

Revision ID: 046
Revises: 045
Create Date: 2026-12-12

Two first-time "Save" taps at once each created a configuration (QA
2026-12-12: 4 saves → 2 to 4 rows), and with two rows every student's and
parent's timetable failed with a server error. Keeps the newest row, which is
the one the admin screen already shows and edits, then makes it a rule.
"""
from alembic import op

revision = '046'
down_revision = '045'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        DELETE FROM timetable_configs c USING timetable_configs keep
         WHERE keep.school_id = c.school_id AND keep.id > c.id
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_timetable_configs_school "
        "ON timetable_configs (school_id)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_timetable_configs_school")
