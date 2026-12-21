"""Maths answers are marked as maths, not as words (QA 2026-12-18)."""
from types import SimpleNamespace

import pytest

from app.routers.student import _question_results


def right(key, typed, kind="vsa"):
    test = SimpleNamespace(questions=[{"id": 1, "type": kind, "answer": key, "marks": 1}])
    return _question_results(test, {"1": typed}, student_id=1, test_id=1)["1"]


CASES = [
    ("x > 5", ["x>5", "5 < x"], ["x < 5", "x = 5", "x ≥ 5"]),
    ("x = -5", ["-5", "x=-5", "minus 5"], ["5", "x = 5"]),
    ("x = 2, y = 3", ["x=2 and y=3", "y=3, x=2", "(2,3)"], ["x=3, y=2", "x=2", "x=2,y=4"]),
    ("x = 2 or x = 3", ["2, 3", "x=3 or x=2"], ["x = 2", "x = 2, x = 4"]),
    ("(2, 3)", ["2,3", "( 2 , 3 )"], ["(3,2)", "(2,-3)", "(-2,3)"]),
    ("2:3", ["2 : 3", "2 to 3"], ["3:2", "2:5"]),
    ("√2", ["root 2", "sqrt(2)", "square root of 2"], ["2", "√3"]),
    ("2√3", ["2 root 3", "2*sqrt(3)"], ["2", "3√2"]),
    ("2x + 3", ["3 + 2x", "2x+3"], ["2x - 3", "2x", "2x+5"]),
    ("(x + 2)(x + 3)", ["(x+3)(x+2)"], ["(x-2)(x-3)", "(x+2)(x-3)"]),
    ("1 1/2", ["1.5", "3/2", "1½"], ["11/2", "1 1/3"]),
    ("3/4", ["0.75", "75%", "three-fourths"], ["4/3", "3/5"]),
    ("₹1,500", ["1500", "Rs 1500", "Rs. 1,500/-"], ["1.5", "150", "15000"]),
    ("₹500", ["Rs. 500", "500 rupees"], ["$500", "50"]),
    ("5 μC", ["5 uC", "5 microcoulomb", "5 x 10^-6 C"], ["5 mC", "5 C"]),
    ("12 cm²", ["12 sq cm", "12 sq. cm"], ["12 cm³", "12 cm"]),
    ("72 km/h", ["72 kmph", "20 m/s"], ["72 m/s"]),
    ("Na⁺", ["Na+"], ["Na", "Na-"]),
    ("+2", ["2", "2+"], ["-2"]),
    ("5 years", ["5", "five", "5 yrs"], ["5 months"]),
    ("26 January 1950", ["26 Jan 1950", "January 26, 1950", "26/01/1950"],
     ["26 January 1947", "26 November 1950"]),
]


@pytest.mark.parametrize("kind", ["vsa", "fill_blank"])
@pytest.mark.parametrize("key,good,bad", CASES)
def test_marked_by_meaning(key, good, bad, kind):
    assert [a for a in good if not right(key, a, kind)] == []
    assert [a for a in bad if right(key, a, kind)] == []


@pytest.mark.parametrize("key,typed", [
    ("1857", "1857 AD"), ("7.4", "pH 7.4"), ("206 bones", "206"), ("10 men", "10"),
    ("2, 4, 6", "2 4 6"), ("300 BC", "in 300 BC"), ("V = IR", "I = V/R"),
    ("J/(kg K)", "J kg^-1 K^-1"), ("CO2 and H2O", "H2O and CO2"),
])
def test_words_still_decide_the_rest(key, typed):
    assert right(key, typed)


def test_letters_in_another_order_are_not_the_same_word():
    assert not right("tea", "eat")
    assert not right("H2O", "HO2")


def test_an_unfactorised_answer_is_not_marked_right():
    assert not right("(x + 2)(x + 3)", "x² + 5x + 6", "fill_blank")


@pytest.mark.parametrize("junk", ["(" * 5000, "9^9^9^9", "x=" * 50, "√" * 120, "1/0", "((x)", "2:" * 99, "log(0)", "√(-1)"])
def test_odd_input_never_fails(junk):
    for key in ("x = 5", "(2, 3)", "2:3", "√2", junk):
        right(key, junk)


# QA 2026-12-21: two of three words matched, so the wrong law scored.
@pytest.mark.parametrize("key, typed, right", [
    ("Newton's second law", "newton's first law", False),
    ("Newton's third law", "Newton's 3rd law", True),
    ("Second World War", "World War II", True),
    ("Second World War", "first world war", False),
    ("Fifth Five Year Plan", "sixth five year plan", False),
    ("Fifth Five Year Plan", "fifth five year plan", True),
    ("Part III", "Part IV", False),
    ("first law of thermodynamics", "first law", True),
])
def test_ordinals_and_number_words_count_as_numbers(key, typed, right):
    from types import SimpleNamespace
    from app.routers.student import _question_results
    test = SimpleNamespace(questions=[{"id": 1, "type": "vsa", "answer": key}], choices=None)
    assert _question_results(test, {"1": typed}, student_id=1, test_id=1)["1"] is right
