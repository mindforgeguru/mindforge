"""Record when a test was published; open online windows at that moment

Revision ID: 045
Revises: 044
Create Date: 2026-12-04

An online test's three days were counted from when it was created, so a draft
reviewed for a few days reached students with little time left, or already
closed. The window now starts at first publish (as auto-quizzes already did),
and published_at records that moment so the app can say a test is new.

Backfill: tests already published keep their window and get published_at =
created_at, the best guess available. Drafts that were never published lose the
deadline they got at creation; it is set when they are published.
"""
from alembic import op

revision = '045'
down_revision = '044'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE tests ADD COLUMN IF NOT EXISTS published_at TIMESTAMPTZ")
    op.execute(
        "UPDATE tests SET published_at = created_at "
        "WHERE is_published AND published_at IS NULL"
    )
    op.execute(
        """
        UPDATE tests t SET expires_at = NULL
         WHERE NOT t.is_published AND t.published_at IS NULL
           AND t.test_type = 'online' AND t.expires_at IS NOT NULL
           AND NOT EXISTS (SELECT 1 FROM test_submissions s WHERE s.test_id = t.id)
        """
    )


def downgrade() -> None:
    op.execute("ALTER TABLE tests DROP COLUMN IF EXISTS published_at")
