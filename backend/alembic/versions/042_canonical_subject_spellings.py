"""Store existing subjects in the app's spelling ("maths" -> "Mathematics").

Subjects were free text until the schemas started normalising them
(schemas/bounds.Subject), so the same subject was stored several ways. Views
grouped by subject split, and exact-name rules — the optional-subject check,
test generation's old-paper match — missed the variants. This rewrites the
rows already stored. New writes are normalised by the schemas.

Only unambiguous spellings are mapped: the case-insensitive name of one of the
app's subjects, or "math"/"maths"/"history and civics". Anything else is left
as it is ("Hindi", "Library", "M", and "english"/"science", which could mean
more than one subject). student_profiles / active_students .additional_subjects
hold codes ("economics", "ai"), not names, and are not touched.

The mapping is copied here on purpose: a migration must keep doing what it did
when it ran, whatever later happens to app/core/subjects.py.

Data only. Re-running is a no-op; there is no downgrade (the old spellings
carried no information worth restoring).

Revision ID: 042
Revises: 041
"""

import json

import sqlalchemy as sa
from alembic import op

revision = '042'
down_revision = '041'
branch_labels = None
depends_on = None

_SUBJECTS = (
    "Mathematics", "Physics", "Chemistry", "Biology", "History & Civics",
    "Geography", "English 1", "English 2", "Computer Applications",
    "Economics", "Environmental Science", "Artificial Intelligence",
)
_CANON = {s.lower(): s for s in _SUBJECTS}
_CANON.update({
    "math": "Mathematics",
    "maths": "Mathematics",
    "history and civics": "History & Civics",
})

# Plain varchar subject columns.
_TABLES = (
    "homework", "grades", "tests", "timetable_slots", "chapter_documents",
    "chapter_presentations", "old_test_papers", "syllabus_entries",
    "pending_tests",
)

# The same key as app.core.subjects.normalize_subject: collapse whitespace,
# lower-case.
_KEY_SQL = "lower(regexp_replace(btrim(subject), '\\s+', ' ', 'g'))"


def _key(value: str) -> str:
    return " ".join(value.split()).lower()


def upgrade() -> None:
    bind = op.get_bind()
    case = " ".join(
        f"WHEN {_KEY_SQL} = :k{i} THEN :v{i}" for i in range(len(_CANON))
    )
    params = {}
    for i, (k, v) in enumerate(_CANON.items()):
        params[f"k{i}"] = k
        params[f"v{i}"] = v
    keys = ", ".join(f":k{i}" for i in range(len(_CANON)))

    for table in _TABLES:
        exists = bind.execute(sa.text(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_name = :t AND column_name = 'subject'"
        ), {"t": table}).first()
        if not exists:
            continue
        bind.execute(sa.text(
            f"UPDATE {table} SET subject = CASE {case} END "
            f"WHERE subject IS NOT NULL AND {_KEY_SQL} IN ({keys}) "
            f"AND subject <> CASE {case} END"
        ), params)

    # teacher_profiles.teachable_subjects: a JSON list of names. Map each,
    # keep unknown ones, and drop duplicates the mapping creates
    # (["maths", "Mathematics"] -> ["Mathematics"]), keeping first-seen order.
    rows = bind.execute(sa.text(
        "SELECT id, teachable_subjects FROM teacher_profiles "
        "WHERE teachable_subjects IS NOT NULL"
    )).all()
    for row_id, subjects in rows:
        if isinstance(subjects, str):
            subjects = json.loads(subjects)
        if not isinstance(subjects, list):
            continue
        out = []
        for s in subjects:
            if not isinstance(s, str):
                out.append(s)
                continue
            mapped = _CANON.get(_key(s), s.strip())
            if mapped not in out:
                out.append(mapped)
        if out != subjects:
            bind.execute(sa.text(
                "UPDATE teacher_profiles SET teachable_subjects = "
                "CAST(:v AS jsonb) WHERE id = :id"
            ), {"v": json.dumps(out), "id": row_id})


def downgrade() -> None:
    pass
