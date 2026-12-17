"""K-17: content shown in generated PDFs must be inert.

reportlab's Paragraph parses intra-paragraph markup (<b>, <font>, <img ...>),
so AI/teacher-supplied question text, options, titles and match columns are an
injection surface: an <img src="http://169.254.169.254/..."> would attempt a
fetch (SSRF), and an unbalanced tag or </para> would raise and break PDF
generation (DoS). `_safe` escapes &, < and > so every such string reaches
reportlab as literal text. These tests lock that in.
"""

import pytest

# The unit-test env stubs reportlab (a fake module without `colors`), so
# importing pdf_service fails there. These are integration checks that need the
# real reportlab (present in the backend container) — skip the whole module when
# it isn't, rather than erroring at collection.
try:
    from app.services.pdf_service import _safe
except Exception:  # pragma: no cover - env-dependent
    pytest.skip(
        "reportlab unavailable (stubbed in the unit env); run in the backend container",
        allow_module_level=True,
    )


# ── the escape itself ────────────────────────────────────────────────────────

@pytest.mark.parametrize("payload", [
    '<img src="http://169.254.169.254/latest/meta-data">',
    "<script>alert(1)</script>",
    '<font color="red">x</font>',
    "</para><img src=x onerror=1>",
    "<unichar code='99'/>",
])
def test_markup_is_neutralised(payload):
    out = _safe(payload)
    # No live angle brackets survive, so reportlab sees text, not tags.
    assert "<" not in out and ">" not in out
    assert "&lt;" in out and "&gt;" in out


def test_ampersand_and_none_are_handled():
    assert _safe("a & b") == "a &amp; b"
    assert _safe(None) == ""          # missing field, not the string "None"
    assert _safe(123) == "123"


# ── the full generators survive a payload and emit a valid PDF ───────────────

@pytest.mark.asyncio
async def test_generators_do_not_crash_on_injection():
    reportlab = pytest.importorskip("reportlab")  # noqa: F841
    from app.services import pdf_service as P

    questions = [
        {"type": "mcq",
         "question": '<img src="http://169.254.169.254/x">Q? <script>alert(1)</script>',
         "options": {"A": '<font color="red">x</font>', "B": "& < >", "C": "c", "D": "d"},
         "answer": "A", "marks": 1,
         "explanation": '</para><img src=x onerror=1>'},
        {"type": "match_following", "question": "Match <b>these</b>",
         "column_a": ['<img src=x>', "two"], "column_b": ["<script>", "2"],
         "answer": "A-1", "marks": 2},
    ]
    paper = await P.generate_offline_test_pdf(
        questions, '<img src="x">Exam & "Title"', grade=8,
        subject="<script>Sci</script>", total_marks=3, time_limit_minutes=30,
    )
    key = await P.generate_answer_key_pdf(
        questions, '<img src="x">Exam', grade=8, subject="Sci", total_marks=3,
    )
    # Valid PDFs, not a reportlab traceback — the escaped payload was inert.
    assert paper[:5] == b"%PDF-" and len(paper) > 1000
    assert key[:5] == b"%PDF-" and len(key) > 1000


# ── plain table cells ────────────────────────────────────────────────────────

def test_report_table_cells_keep_names_as_typed():
    """Names are drawn as typed: the attendance and marks reports once printed
    "Ab & Cd" as "Ab &amp; Cd" and tags as "&lt;b&gt;". Cells are Paragraphs
    (so long names wrap, 2026-12-17); this reads the text they draw."""
    import asyncio
    import inspect
    from app.services import pdf_service as p

    names = ["Ab & Cd", "<b>bold", "d'souza"]
    seen = []
    real = p._report_table

    def spy(rows, *a, **k):
        seen.extend("".join(f.text for f in r[0].frags) for r in rows[1:])
        return real(rows, *a, **k)

    p._report_table = spy
    try:
        rows = [{"student": n, "present": 1, "absent": 0, "percent": 100.0, "low": False}
                for n in names]
        coro = p.generate_attendance_report(rows, 8, "Nov 2026", school={"name": "S", "logo": None})
        asyncio.run(coro) if inspect.iscoroutine(coro) else coro
    finally:
        p._report_table = real
    assert seen == names


def test_a_long_username_wraps_inside_its_column():
    """Usernames have no spaces; a long one ran across the other columns and
    off the page, because plain cells don't wrap (2026-12-17)."""
    import asyncio
    import fitz
    from app.services import pdf_service as p

    summ = [dict(username="x" * 100, grade=8, total_fee=40000, total_paid=0,
                 balance_due=40000, refund_due=0, payments=[], fee_breakdown=[],
                 fee_set=True)]
    pdf = asyncio.run(p.generate_pending_fees_report(summ, "2026-27",
                                                     school={"name": "S", "logo": None}))
    with fitz.open(stream=pdf, filetype="pdf") as doc:
        page = doc[0]
        spans = [s for b in page.get_text("dict")["blocks"]
                 for line in b.get("lines", []) for s in line["spans"]
                 if "x" in s["text"]]
        left = min(s["bbox"][0] for s in spans)
        right = max(s["bbox"][2] for s in spans)
        assert right - left <= 7 * 28.35  # inside the 7 cm Student column
        assert page.get_text().replace("\n", "").count("x") == 100
