"""Written-answer types can't be put on an online test by editing (QA 2026-12-13)."""
from app.core.question_shape import OFFLINE_ONLY_TYPES


def test_offline_only_types_match_the_generation_rule():
    # generate_test refuses exactly these four for online tests.
    assert set(OFFLINE_ONLY_TYPES) == {"match_following", "short_answer", "long_answer", "diagram"}
    assert "vsa" not in OFFLINE_ONLY_TYPES and "numerical" not in OFFLINE_ONLY_TYPES
