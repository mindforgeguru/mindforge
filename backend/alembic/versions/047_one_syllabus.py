"""One syllabus per teacher, grade and subject

Revision ID: 047
Revises: 046
Create Date: 2026-12-12

Upload replaces a teacher's syllabus by deleting the old row and inserting
the new one, after an AI scan that takes seconds. Two uploads at once both
inserted (QA 2026-12-12), and every later upload for that grade and subject
then failed with a server error. Keeps the newest row, then makes it a rule.
"""
from alembic import op

revision = '047'
down_revision = '046'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        DELETE FROM syllabus_entries s USING syllabus_entries keep
         WHERE keep.teacher_id = s.teacher_id AND keep.grade = s.grade
           AND keep.subject = s.subject AND keep.id > s.id
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_syllabus_teacher_grade_subject "
        "ON syllabus_entries (teacher_id, grade, subject)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_syllabus_teacher_grade_subject")
