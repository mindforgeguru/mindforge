"""A presentation outlives the teacher who made it

Revision ID: 050
Revises: 049
Create Date: 2026-12-22

Presentations are kept for the school and reused every year. Deleting the
account of the teacher who made one used to delete the presentation too
(ON DELETE CASCADE); now only the maker's name is lost.
"""
from alembic import op

revision = '050'
down_revision = '049'
branch_labels = None
depends_on = None

_FK = 'chapter_presentations_created_by_teacher_id_fkey'


def upgrade() -> None:
    op.alter_column('chapter_presentations', 'created_by_teacher_id', nullable=True)
    op.drop_constraint(_FK, 'chapter_presentations', type_='foreignkey')
    op.create_foreign_key(_FK, 'chapter_presentations', 'users',
                          ['created_by_teacher_id'], ['id'], ondelete='SET NULL')


def downgrade() -> None:
    op.drop_constraint(_FK, 'chapter_presentations', type_='foreignkey')
    op.create_foreign_key(_FK, 'chapter_presentations', 'users',
                          ['created_by_teacher_id'], ['id'], ondelete='CASCADE')
    # A maker is required again: give ownerless decks to one of the school's admins.
    op.execute("UPDATE chapter_presentations p SET created_by_teacher_id = ("
               "SELECT min(u.id) FROM users u WHERE u.school_id = p.school_id "
               "AND u.role = 'admin') WHERE created_by_teacher_id IS NULL")
    op.alter_column('chapter_presentations', 'created_by_teacher_id', nullable=False)
