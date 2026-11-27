"""
A published test is never left with no questions (J-05).

Falsified: drop the check from update_test_questions and the owner can save
[] on a live test; students then see a 0-question, 0-minute paper.
"""

from app.core.test_publishing import (
    EMPTY_ON_PUBLISH,
    EMPTY_WHILE_PUBLISHED,
    empty_paper_error,
)


def test_emptying_a_published_test_is_refused():
    assert empty_paper_error(published=True, questions=[]) == EMPTY_WHILE_PUBLISHED


def test_publishing_an_empty_test_is_refused():
    assert empty_paper_error(published=True, questions=None, publishing=True) == EMPTY_ON_PUBLISH


def test_editing_a_published_test_with_questions_is_fine():
    assert empty_paper_error(published=True, questions=[{"id": 1}]) is None


def test_an_unpublished_test_may_be_emptied():
    assert empty_paper_error(published=False, questions=[]) is None
