import importlib.util
from pathlib import Path

from app.core.subjects import SUBJECTS, normalize_subject

_PATH = Path(__file__).resolve().parents[1] / "alembic/versions/042_canonical_subject_spellings.py"
_spec = importlib.util.spec_from_file_location("m042", _PATH)
m042 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m042)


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
