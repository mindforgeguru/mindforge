"""
Offline test PDFs render MCQ options whatever shape they were saved in.

Falsified: use q["options"] directly and list/string options raise TypeError
(both PDF downloads returned 500).
"""

from app.core.pdf_options import options_map as _options_map


def test_dict_is_kept():
    assert _options_map({"A": "x", "B": "y"}) == {"A": "x", "B": "y"}


def test_list_is_lettered():
    assert _options_map(["x", "y", "z"]) == {"A": "x", "B": "y", "C": "z"}


def test_anything_else_is_empty():
    assert _options_map("ABCD") == {}
    assert _options_map(None) == {}


def test_lowercase_letter_keys_print_as_capitals():
    # The PDF prints options A-D only; a paper keyed a-d printed no options
    # (2026-12-10).
    assert _options_map({"a": "x", "b": "y"}) == {"A": "x", "B": "y"}


def test_other_keys_left_alone():
    assert _options_map({"A": "x", "a": "y"}) == {"A": "x", "a": "y"}
    assert _options_map({"one": "x"}) == {"one": "x"}
