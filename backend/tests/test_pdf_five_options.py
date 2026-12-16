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


def test_section_letters_and_marks_add_up():
    from app.core.paper_marks import paper_total
    q = [{"id": 1, "type": "mcq", "question": "M1", "options": {"A": "a", "B": "b"}, "answer": "A", "marks": 1},
         {"id": 2, "type": "fill_blank", "question": "F", "answer": "x", "marks": 0.5},
         {"id": 3, "type": "short_answer", "question": "S1", "answer": "x", "marks": 3},
         {"id": 4, "type": "short_answer", "question": "S2", "answer": "x", "marks": 3},
         {"id": 5, "type": "long_answer", "question": "L1", "answer": "x", "marks": 5},
         {"id": 6, "type": "long_answer", "question": "L2", "answer": "x", "marks": 5}]
    text = _text(asyncio.run(generate_offline_test_pdf(
        q, "QA", grade=9, subject="S", total_marks=paper_total(q, offline=True))))
    assert "Total Marks: 9.5" in text
    for line in ("Section A — Multiple Choice Questions  [1 mark]", "Section B — Fill in the Blanks  [0.5 marks]",
                 "Section C — Short Answer Questions", "[3 marks]", "Section D — Long Answer Questions", "[5 marks]"):
        assert line.replace("  ", " ") in text.replace("  ", " "), line
    assert "Section F" not in text


def test_instructions_mention_choice_sections():
    q = [{"id": i, "type": "short_answer", "question": f"S{i}", "answer": "x", "marks": 3} for i in (1, 2)]
    text = _text(asyncio.run(generate_offline_test_pdf(q, "QA", grade=9, subject="S", total_marks=3)))
    assert "except where a section says how many to attempt" in " ".join(text.split())
    plain = _text(asyncio.run(generate_offline_test_pdf(Q, "QA", grade=9, subject="S", total_marks=1)))
    assert "except where" not in plain
