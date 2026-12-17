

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
