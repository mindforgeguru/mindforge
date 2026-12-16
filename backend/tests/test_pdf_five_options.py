"""The paper and answer key print every MCQ option, not only A-D (QA 2026-12-16)."""
import asyncio

import fitz

from app.services.pdf_service import generate_answer_key_pdf, generate_offline_test_pdf

Q = [{"id": 1, "type": "mcq", "question": "Pick the gas", "marks": 1, "answer": "E",
      "options": {"A": "Iron", "B": "Gold", "C": "Salt", "D": "Sand", "E": "Oxygen"}}]


def _text(pdf: bytes) -> str:
    return "".join(p.get_text() for p in fitz.open(stream=pdf, filetype="pdf"))


def test_fifth_option_is_printed():
    paper = asyncio.run(generate_offline_test_pdf(Q, "QA", grade=9, subject="Science", total_marks=1))
    key = asyncio.run(generate_answer_key_pdf(Q, "QA", grade=9, subject="Science", total_marks=1))
    assert "(E) Oxygen" in _text(paper)
    assert "(E) Oxygen" in _text(key)


def test_match_answer_blanks_only_for_column_a_items():
    q = [{"id": 1, "type": "match_following", "question": "Match the organ", "marks": 3,
          "column_a": ["Heart", "Lungs", "Kidney"],
          "column_b": ["Filters blood", "Pumps blood", "Breathing", "Digestion"],
          "answer": "A-2, B-3, C-1"}]
    text = _text(asyncio.run(generate_offline_test_pdf(q, "QA", grade=9, subject="S", total_marks=3)))
    assert "C — ___" in text and "D — ___" not in text
