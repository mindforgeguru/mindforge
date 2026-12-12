"""Indian grouping, a leading point and a typed minus sign (QA 2026-12-13)."""

from app.core.numeric_answer import numeric_answer_is_correct as c


def test_indian_and_western_grouping():
    assert c("1,00,000", "100000") and c("100000", "1,00,000")
    assert c("10,50,000 rupees", "1050000") and c("1,000,000", "10,00,000")
    assert c("1,200 m", "1200")
    assert c("2", "1,00,000") is False
    assert c("3,45", "345") is False      # not a grouping: a list
    assert c("1,2,3", "1") is True        # first number still decides


def test_leading_point_and_minus_sign():
    assert c(".5", "0.5") and c("0.5", ".5")
    assert c("−5", "-5") and c("-5", "5") is False
