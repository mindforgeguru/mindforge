import ast
from pathlib import Path

from app.core.subjects import SUBJECTS, normalize_subject

# Read the migration's constants from its source rather than importing it:
# importing pulls in `alembic.op`, and here `alembic` resolves to the
# project's own alembic/ folder.
_PATH = Path(__file__).resolve().parents[1] / "alembic/versions/042_canonical_subject_spellings.py"
_tree = ast.parse(_PATH.read_text())
_consts = {}
for node in _tree.body:
    if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
        if node.targets[0].id in ("_SUBJECTS",):
            _consts["_SUBJECTS"] = ast.literal_eval(node.value)
    if (isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)
            and getattr(node.value.func, "attr", "") == "update"):
        _consts["_ALIASES"] = ast.literal_eval(node.value.args[0])


class m042:
    _SUBJECTS = _consts["_SUBJECTS"]
    _CANON = {s.lower(): s for s in _SUBJECTS} | _consts["_ALIASES"]

    @staticmethod
    def _key(value):
        return " ".join(value.split()).lower()


def test_mapping_agrees_with_the_app_today():
    # The migration keeps its own copy; at the time it was written the two
    # must agree, or rows would be rewritten to a spelling the app doesn't use.
    for key, canonical in m042._CANON.items():
        assert normalize_subject(key) == canonical
    assert set(m042._SUBJECTS) == set(SUBJECTS)


def test_ambiguous_and_unknown_are_not_mapped():
    for v in ("english", "science", "hindi", "m", "library"):
        assert m042._key(v) not in m042._CANON


def test_key_collapses_case_and_spaces():
    assert m042._CANON[m042._key("  History   and Civics ")] == "History & Civics"
