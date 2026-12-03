"""Uniqueness rules some databases never got

Revision ID: 044
Revises: 043
Create Date: 2026-12-03

One attendance mark per student and period, one attempt per student and test,
one XP award per event. They came from init_db.sql and migration 021, so a
database whose tables the app created (then stamped) has none of them, and a
double tap there can store a mark or an attempt twice. No-op elsewhere.
"""
from alembic import op
from sqlalchemy import text

revision = '044'
down_revision = '043'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The attendance save already treats the oldest row as the real one.
    op.execute(
        """
        DELETE FROM attendance a USING attendance keep
         WHERE keep.student_id = a.student_id AND keep.date = a.date
           AND keep.period = a.period AND keep.id < a.id
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uidx_attendance_student_date_period "
        "ON attendance (student_id, date, period)"
    )

    op.execute(
        """
        DELETE FROM xp_transactions x USING xp_transactions keep
         WHERE x.reference_id IS NOT NULL
           AND keep.student_id = x.student_id AND keep.reason = x.reason
           AND keep.reference_id = x.reference_id AND keep.id < x.id
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS uq_xp_txn_student_reason_ref
        ON xp_transactions (student_id, reason, reference_id)
        WHERE reference_id IS NOT NULL
        """
    )

    # A student's finished work is never deleted here: only unfinished extras
    # beside another attempt. If two finished ones remain, leave the rule off.
    op.execute(
        """
        DELETE FROM test_submissions s USING test_submissions keep
         WHERE keep.test_id = s.test_id AND keep.student_id = s.student_id
           AND keep.id <> s.id AND NOT s.is_finalized
           AND (keep.is_finalized OR keep.id < s.id)
        """
    )
    doubled = op.get_bind().execute(text(
        "SELECT count(*) FROM (SELECT 1 FROM test_submissions "
        "GROUP BY test_id, student_id HAVING count(*) > 1) d"
    )).scalar()
    if doubled:
        print(f"044: {doubled} student/test pairs have two finished attempts; "
              f"uidx_submission_test_student not created.")
    else:
        op.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS uidx_submission_test_student "
            "ON test_submissions (test_id, student_id)"
        )


def downgrade() -> None:
    # Nothing to undo: other databases had these rules before this migration.
    pass
