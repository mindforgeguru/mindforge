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


def test_unit_powers_are_not_numbers_to_match():
    assert c("9.8", "9.8 m/s^2") and c("9.8 m/s²", "9.8 m/s^2") and c("9.8", "9.8 m/s2")
    assert c("5", "5 cm^2") and c("9.8", "9.8 m s^-2")
    assert c("21 m/s^2", "20 m/s^2") is False
    assert c("6.02", "6.02 × 10^23") is False   # a power of ten still counts
    assert c("Rs5", "5")                         # currency isn't a unit power


def test_fractions_are_read_by_value():
    assert c("0.5", "1/2") and c("2/4", "1/2") and c("0.33", "1/3")
    assert c("2 1/2", "5/2") and c("2.5", "2 1/2") and c("-1/2", "-0.5")
    assert c("3/4", "1/2") is False and c("1/2", "-0.5") is False
    assert c("20 m/s", "20 m/s")              # a unit's slash isn't a fraction
