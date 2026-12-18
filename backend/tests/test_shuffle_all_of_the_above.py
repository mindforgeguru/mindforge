"""Options that refer to the others must still make sense after the shuffle:
a real paper printed "a) all above are true" first (QA 2026-12-18)."""
import random

import pytest

from app.core.paper_shuffle import shuffle_mcq_options, shuffle_paper


def _q(options, answer):
    return {"type": "mcq", "question": "?", "answer": answer,
            "options": dict(zip("ABCD", options))}


@pytest.mark.parametrize("text", [
    "all above are true", "All of the above", "None of these", "none",
    "(d) All of these", "Both of the above", "उपरोक्त सभी", "इनमें से कोई नहीं"])
@pytest.mark.parametrize("answer", "ABCD")
def test_it_stays_last_and_the_answer_follows(text, answer):
    q = _q(["one", "two", "three", text], answer)
    for target in (None, 0, 1, 2, 3):
        for seed in range(10):
            out = shuffle_mcq_options(q, random.Random(seed), target)
            assert out["options"]["D"] == text
            assert out["options"][out["answer"]] == q["options"][answer]
            assert sorted(out["options"].values()) == sorted(q["options"].values())


def test_options_that_name_letters_are_not_moved():
    q = _q(["one", "two", "three", "Both (a) and (c)"], "D")
    assert all(shuffle_mcq_options(q, random.Random(s)) == q for s in range(10))


def test_ordinary_options_still_move():
    q = _q(["all the mass", "a straight line", "above the sun", "R/4"], "A")
    seen = {shuffle_mcq_options(q, random.Random(s))["answer"] for s in range(50)}
    assert seen == set("ABCD")


def test_a_whole_paper_keeps_its_answers():
    qs = [_q([f"r{i}", "x", "y", "All of the above"], "A") for i in range(12)]
    for q in shuffle_paper(qs, random.Random(1)):
        assert q["options"][q["answer"]].startswith("r")
        assert q["options"]["D"] == "All of the above"


# ── Online tests: shuffled per student when shown ────────────────────────────

def _online(options, answer, marked=True):
    from types import SimpleNamespace
    from app.core.paper_shuffle import mark_option_order
    q = {"id": 1, "marks": 1, **_q(options, answer)}
    return SimpleNamespace(id=7, total_marks=1,
                           questions=mark_option_order([q]) if marked else [q])


@pytest.mark.parametrize("options", [
    ["one", "two", "three", "All of the above"],
    ["one", "two", "three", "Both (a) and (c)"],
    ["one", "All of these", "two", "None of these"]])
@pytest.mark.parametrize("answer", "ABCD")
def test_online_shows_marks_and_reviews_the_same_order(options, answer):
    from app.routers import student as st
    t = _online(options, answer)
    right = dict(zip("ABCD", options))[answer]
    for s in range(1, 25):
        ids = dict(student_id=s, test_id=7)
        shown = st._personalize_questions(t.questions, **ids)[0]
        assert shown["options"]["D"] == options[3]
        if "Both" in options[3]:
            assert list(shown["options"].values()) == options
        for letter, text in shown["options"].items():
            assert st._grade_submission(t, {"1": letter}, **ids) == (text == right)
        seen = st._personalize_questions_for_review(t.questions, **ids)[0]
        assert seen["options"] == shown["options"]
        assert seen["options"][seen["answer"]] == right


def test_a_test_made_before_keeps_the_order_its_students_saw():
    from app.routers import student as st
    import random as r
    t = _online(["one", "two", "three", "All of the above"], "A", marked=False)
    for s in range(1, 25):
        keys = list("ABCD")
        r.Random(st._seed_int(s, 7, 1, "opts")).shuffle(keys)
        shown = st._personalize_questions(t.questions, student_id=s, test_id=7)[0]
        assert list(shown["options"].values()) == [t.questions[0]["options"][k] for k in keys]


def test_every_way_to_make_an_online_test_uses_the_rule():
    import inspect
    from app.routers import presentations, teacher
    assert "mark_option_order(mcqs)" in inspect.getsource(presentations)
    for route in (teacher.generate_test, teacher.update_test_questions):
        assert "mark_option_order(questions)" in inspect.getsource(route)
