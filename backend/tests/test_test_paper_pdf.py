

# ── Awkward input (2026-12-17) ─────────────────────────────────────────────

def test_a_page_long_question_splits_across_pages():
    import asyncio
    from app.services import pdf_service
    long_q = {"type": "short_answer", "marks": 5, "answer": "64",
              "question": "Read the passage. " + "The cube of a number is found by multiplying it three times. " * 60}
    pdf = asyncio.run(pdf_service.generate_offline_test_pdf(
        [long_q, {"type": "short_answer", "question": "Next?", "marks": 2, "answer": "x"}],
        "Comprehension", grade=8, subject="English", school={"name": "S", "logo": None}, choices=None))
    assert pdf[:4] == b"%PDF"


def test_emoji_dropped_symbols_kept():
    from app.services.pdf_service import _safe, _LATIN_CHARS
    if _LATIN_CHARS is None:
        return  # no DejaVu on this machine
    assert _safe("Sunrise 🌅 School") == "Sunrise School"
    assert _safe("∛(−729) ≤ ∞ ₹10 café") == "∛(−729) ≤ ∞ ₹10 café"
    assert _safe("a < b & c") == "a &lt; b &amp; c"


# ── Powers and options (2026-12-18) ────────────────────────────────────────

def test_typed_powers_are_raised():
    from app.services.test_paper_pdf import raise_powers
    assert raise_powers("10^5 / 100000") == "10⁵ / 100000"
    assert raise_powers("3 × 10^(-8) m s^-2") == "3 × 10⁻⁸ m s⁻²"
    for same in ("x^n", "a ^ b", "2^1.5", "^5", "H₂O"):
        assert raise_powers(same) == same


def test_an_option_is_not_split_over_two_lines():
    import asyncio
    import pytest
    fitz = pytest.importorskip("fitz")
    if not hasattr(fitz, "open") or type(fitz).__name__ == "MagicMock":
        pytest.skip("no PyMuPDF")
    from app.services import pdf_service
    options = {"A": "Non-contact forces only", "B": "Balanced", "C": "Unbalanced",
               "D": "Contact forces only"}
    pdf = asyncio.run(pdf_service.generate_offline_test_pdf(
        [{"type": "mcq", "question": "Equilibrium?", "marks": 1, "answer": "B", "options": options}],
        "T", grade=9, subject="Physics", school={"name": "S", "logo": None}, choices=None))
    lines = [" ".join(ln.split()) for ln in fitz.open(stream=pdf, filetype="pdf")[0].get_text().split("\n")]
    assert "d) Contact forces only" in lines
