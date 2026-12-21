"""Option shuffle rule 3 (QA 2026-12-21).

Assertion–Reason options keep their standard order, and "both/neither of
them" stays last. Online questions saved under rule 2 must rebuild exactly
the order their attempts were shown, or saved letters would be marked against
other options, so rule 2 is frozen.
"""

from app.core.paper_shuffle import ORDER_RULE, mark_option_order, split_options
from app.routers.student import _mcq_display_order

AR = {
    "A": "Both A and R are true and R is the correct explanation of A",
    "B": "Both A and R are true but R is not the correct explanation of A",
    "C": "A is true but R is false",
    "D": "A is false but R is true",
}
THEM = {"A": "Iron", "B": "Copper", "C": "Both of them", "D": "Neither of them"}


def test_rule_3_keeps_assertion_reason_in_order():
    assert split_options(AR) == ([], ["A", "B", "C", "D"])


def test_rule_3_keeps_of_them_options_last():
    assert split_options(THEM) == (["A", "B"], ["C", "D"])


def test_rule_2_is_unchanged_for_saved_attempts():
    assert split_options(AR, 2) == (["A", "B", "C", "D"], [])
    assert split_options(THEM, 2) == (["A", "B", "C", "D"], [])


def test_new_questions_get_rule_3_and_rebuild_their_own_order():
    q = {"id": 1, "type": "mcq", "options": dict(AR), "answer": "A"}
    mark_option_order([q])
    assert q[ORDER_RULE] == 3
    assert _mcq_display_order(1, list(AR), student_id=5, test_id=9, question=q) == list(AR)
    old = dict(q, **{ORDER_RULE: 2})
    shown = _mcq_display_order(1, list(AR), student_id=5, test_id=9, question=old)
    # Same as before this change: the plain per-student shuffle of all four.
    import random
    from app.routers.student import _seed_int
    expected = list(AR)
    random.Random(_seed_int(5, 9, 1, "opts")).shuffle(expected)
    assert shown == expected
