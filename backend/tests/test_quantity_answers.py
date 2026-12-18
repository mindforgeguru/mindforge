"""Numbers, powers of ten and units in typed answers (QA 2026-12-18).

Marked through the real marker. "9.8 m/s²" scored 0 for a key of "9.8 m s⁻²",
and "105" was right for "10⁵"."""
from types import SimpleNamespace

import pytest

from app.routers.student import _question_results


def _mark(kind, key, typed):
    test = SimpleNamespace(id=1, questions=[{"id": 1, "type": kind, "answer": key}])
    return _question_results(test, {"1": typed}, student_id=1, test_id=1)["1"]


RIGHT = [
    ("10^5 / 100000", "10⁵"), ("10^5 / 100000", "10^5"), ("10^5 / 100000", "1,00,000"),
    ("10⁵", "100000"), ("10⁻¹¹", "10^-11"), ("m s⁻²", "m/s²"), ("m s⁻²", "m/s^2"),
    ("m s⁻²", "ms-2"), ("m s⁻¹", "metre per second"), ("N s", "Ns"),
    ("kg m s⁻¹", "kg m/s"), ("N m² kg⁻²", "Nm^2/kg^2"), ("J/kg K", "J kg⁻¹ K⁻¹"),
    ("siemen / ohm⁻¹", "siemens"), ("siemen / ohm⁻¹", "ohm^-1"),
    ("9.8 m s⁻²", "9.8 m/s2"), ("9.8 m s⁻²", "9.81 m/s²"), ("9.8 m s⁻²", "9.8"),
    ("one-sixth / 1/6", "1/6"), ("one-sixth / 1/6", "⅙"), ("one-sixth / 1/6", "one sixth"),
    ("3 × 10⁸ m/s", "3x10^8 m/s"), ("3 × 10⁸ m/s", "300000000 m/s"),
    ("1.6 × 10⁻¹⁹ C", "1.6e-19"), ("36000 J", "36 kJ"), ("36000 J", "36,000 J"),
    ("1.5", "1.50"), ("1.5", "1.5 V"), ("unit / one ampere", "1 ampere"),
    ("25 °C", "25 C"), ("25 °C", "25 degree celsius"), ("kilowatt-hour", "kWh"),
    ("Ω", "ohm"), ("newton", "N"), ("x²", "x^2"), ("50%", "50 percent"), ("7", "seven"),
    ("Delhi / New Delhi", "delhi"), ("siemen / ohm⁻¹", "siemen / ohm⁻¹")]
WRONG = [
    ("10⁵", "105"), ("10^5 / 100000", "1000"), ("10⁻¹¹", "10^11"), ("m s⁻²", "m/s"),
    ("m/s", "m"), ("N s", "N/s"), ("kg m s⁻¹", "kg m s⁻²"), ("siemen / ohm⁻¹", "ohm"),
    ("9.8 m s⁻²", "98 m/s²"), ("9.8 m s⁻²", "9.8 m/s"), ("9.8 m s⁻²", "10 m/s²"),
    ("1/6", "6"), ("1/6", "1"), ("one-sixth / 1/6", "1/7"), ("one-sixth / 1/6", "6"),
    ("3 × 10⁸ m/s", "3 x 108 m/s"), ("6.67 × 10⁻¹¹", "6.67x10^11"), ("1.5", "1,5"),
    ("-5", "5"), ("7 cm", "7 m"), ("kilowatt-hour", "kilowatt"),
    ("Al", "La"), ("Na", "An"), ("gas", "sag")]


@pytest.mark.parametrize("kind", ["fill_blank", "vsa"])
@pytest.mark.parametrize("key,typed", RIGHT)
def test_the_same_quantity_written_another_way_is_right(kind, key, typed):
    assert _mark(kind, key, typed)


@pytest.mark.parametrize("kind", ["fill_blank", "vsa"])
@pytest.mark.parametrize("key,typed", WRONG)
def test_another_quantity_is_wrong(kind, key, typed):
    assert not _mark(kind, key, typed)


@pytest.mark.parametrize("key,typed,right", [
    ("3 × 10⁸ m/s", "3x10^8", True), ("3 × 10⁸ m/s", "3 × 10¹¹", False),
    ("36000 J", "36 kJ", True), ("5 kg", "5 g", True),   # units ignored, as before
    ("a = 5 m s⁻², v = 25 m s⁻¹", "5 and 25", True), ("2000 N", "200", False)])
def test_numerical_questions(key, typed, right):
    assert _mark("numerical", key, typed) == right


@pytest.mark.parametrize("key,typed,right", [
    ("Article 21", "Article 14", False), ("Article 21", "article 21", True),
    ("8 protons", "6 protons", False), ("1914 to 1918", "1914", True),
    ("Isaac Newton", "Newton", True)])
def test_a_different_number_beside_the_right_words(key, typed, right):
    assert _mark("vsa", key, typed) == right


@pytest.mark.parametrize("junk", [
    "", " ", "/", "10^", "1/0", "10^999999999", "9" * 400, "m/", "/s", "^2", "e5",
    "-", ".", "10^-", "m" * 5000, "ms" * 30, "1e999", "٣", "½½", "m^9999999", "0 m"])
def test_nothing_typed_can_break_marking(junk):
    for key in ("10⁵", "m s⁻²", "9.8 m s⁻²", junk):
        for kind in ("fill_blank", "vsa", "numerical"):
            _mark(kind, key, junk)
