from app.core.money import inr


def test_lakh_and_crore_grouping():
    assert inr(10_000_000) == "1,00,00,000.00"
    assert inr(123_456.5) == "1,23,456.50"
    assert inr(40_000) == "40,000.00"
    assert inr(999) == "999.00"


def test_small_negative_and_whole():
    assert inr(0.5) == "0.50"
    assert inr(-1_50_000) == "-1,50,000.00"
    assert inr(1_00_000, decimals=0) == "1,00,000"
