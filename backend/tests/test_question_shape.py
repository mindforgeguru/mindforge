"""Edited questions are normalised like generated ones (QA 2026-12-13)."""

from app.core.question_shape import clean_edited_question


def _q(**k):
    q = {"type": "vsa", "question": "What is 2+2?", "answer": "4", "marks": 1}
    q.update(k)
    return q


def test_malformed_questions_are_refused():
    for bad in (_q(question="‮"), _q(question="x" * 5001), _q(type={"a": 1}),
                _q(type="essay_poem"), _q(answer=[[1]]), _q(options=5)):
        assert clean_edited_question(bad, 1) is not None, bad


def test_shapes_are_normalised():
    q = _q(type="True_False", answer=True, extra="x", question="Sky\r\nis blue​")
    assert clean_edited_question(q, 1) is None
    assert q == {"type": "true_false", "question": "Sky\nis blue", "answer": "True", "marks": 1, "options": None}
    q = _q(question=12345, answer=None)
    assert clean_edited_question(q, 1) is None and q["question"] == "12345" and q["answer"] == ""


def test_match_following_columns_kept_as_text():
    q = {"type": "match_following", "question": "Match", "column_a": ["a", 2], "column_b": ["1", "2"], "answer": "A-1", "marks": 2}
    assert clean_edited_question(q, 1) is None and q["column_a"] == ["a", "2"]
    q["column_a"] = [{"x": 1}]
    assert clean_edited_question(q, 1) is not None


def test_match_following_needs_both_columns():
    assert clean_edited_question({"type": "match_following", "question": "Match", "answer": "A-1", "marks": 1}, 1)
