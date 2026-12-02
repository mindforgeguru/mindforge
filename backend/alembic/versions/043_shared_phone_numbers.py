"""Let accounts in a school share a phone number (siblings on a family phone).

Each school allowed one live account per phone: sign-up, the admin's user
editor and this index all refused a second. Siblings commonly register with a
parent's phone, which students are required to give, so the second child was
turned away with "Registration could not be completed…". The number is only a
contact detail; nothing signs in, recovers or sends pushes by it. By the
owner's decision (2026-12-02) the rule is dropped.

Revision ID: 043
Revises: 042
"""
from alembic import op

revision = '043'
down_revision = '042'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_users_school_phone_live")


def downgrade() -> None:
    # Fails once two live accounts in a school share a phone, which this
    # migration exists to permit. Check first:
    #   SELECT school_id, phone FROM users
    #    WHERE phone IS NOT NULL AND deleted_at IS NULL
    #    GROUP BY school_id, phone HAVING count(*) > 1;
    op.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS ix_users_school_phone_live
        ON users (school_id, phone)
        WHERE phone IS NOT NULL AND deleted_at IS NULL
        """
    )
