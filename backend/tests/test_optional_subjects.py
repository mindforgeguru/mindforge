"""
Optional-subject tests count only for students who chose the subject.

Falsified: make takes_subject() ignore the opt-in and an Economics quiz's
missed-test sweep zeroes every student in the grade (64 on the local stack).
"""

from app.core.optional_subjects import optional_code_for, takes_subject


def test_core_subject_is_taken_by_everyone():
    assert takes_subject([], "Mathematics")
    assert takes_subject(None, "Mathematics")


def test_optional_subject_needs_the_opt_in():
    assert not takes_subject([], "Economics")
    assert not takes_subject(["ai"], "Economics")
    assert takes_subject(["economics"], "Economics")


def test_every_optional_subject_has_a_code():
    assert optional_code_for("Artificial Intelligence") == "ai"
    assert optional_code_for("Computer Applications") == "computer"
    assert optional_code_for("Science") is None
