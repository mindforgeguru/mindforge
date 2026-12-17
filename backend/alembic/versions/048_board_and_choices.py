"""School board and offline-paper choices

Revision ID: 048
Revises: 047
Create Date: 2026-12-17

The AI writes tests and slides for the school's own board (ICSE, CBSE, or
a board the admin types in, such as a state board) rather than always ICSE. An offline paper remembers how many questions of
each choice section a student attempts ("attempt any 3 of 5"), so editing
its questions keeps the same rule; papers made before this keep the old one
(one spare question per section).
"""
import sqlalchemy as sa
from alembic import op

revision = '048'
down_revision = '047'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('schools', sa.Column(
        'board', sa.String(60), nullable=False, server_default='ICSE'))
    op.add_column('tests', sa.Column('choices', sa.JSON, nullable=True))


def downgrade() -> None:
    op.drop_column('tests', 'choices')
    op.drop_column('schools', 'board')
