"""One pasted keyword list no longer scores every short answer (QA 2026-12-13)."""
from types import SimpleNamespace

from app.routers.student import _question_results

DUMP = ("light chlorophyll energy glucose oxygen carbon dioxide water mitochondria "
        "nucleus cell chemical photosynthesis respiration stomata sun")


def _right(key, answer):
    t = SimpleNamespace(questions=[{"id": 1, "type": "vsa", "question": "q", "answer": key, "marks": 1}])
    return _question_results(t, {"1": answer}, student_id=1, test_id=1)["1"]


def test_keyword_dump_is_not_marked_right():
    assert not _right("Mitochondria", DUMP)
    assert not _right("Chlorophyll absorbs light energy", DUMP)


def test_full_sentence_answers_still_count():
    assert _right("Mitochondria", "Mitochondria is known as the powerhouse of the cell")
    assert _right("Chlorophyll absorbs light energy",
                  "Chlorophyll, the green pigment in leaves, absorbs light energy from the sun")
    assert _right("Carbon dioxide enters through stomata",
                  "Carbon dioxide gas from the air enters the leaf through tiny pores called "
                  "stomata on the lower surface")


def test_singular_and_plural_match():
    assert _right("Chloroplasts", "Chloroplast") and _right("Chloroplast", "chloroplasts")
    assert _right("Batteries", "battery") and not _right("Delhi", "Mumbai")


def test_hindi_fillers_are_not_keywords():
    assert not _right("जल का", "का")
    assert _right("जल का", "जल") and _right("भारत की राजधानी", "भारत राजधानी")
