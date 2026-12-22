"""The school's own subject list

Revision ID: 049
Revises: 048
Create Date: 2026-12-22

The admin sets which subjects the school teaches and in which grades; teachers
pick from it. NULL (every school at first) means the app's own subjects, so
nothing changes until an admin edits the list.
"""
import sqlalchemy as sa
from alembic import op

revision = '049'
down_revision = '048'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('schools', sa.Column('subjects', sa.JSON(none_as_null=True), nullable=True))


def downgrade() -> None:
    op.drop_column('schools', 'subjects')
