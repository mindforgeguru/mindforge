"""How many pages may be sent to Claude (QA 2026-12-18).

Claude reads each PDF page as a picture plus its text, about 3,000-4,500
tokens, and takes at most 600 pages and 1M tokens in one request. There was no
page limit: a whole textbook fitted the 25 MB upload and then failed, or cost
dollars, every time a test was made from it. Real chapters run 10-40 pages.
"""
import fitz  # PyMuPDF

MAX_PDF_PAGES = 100      # one uploaded PDF
MAX_TEST_PAGES = 150     # everything sent for one test
SCAN_PAGES = 5           # enough to tell a paper's grade, subject and chapter


def too_long_message(pages: int, what: str = "That PDF") -> str:
    return (f"{what} has {pages} pages; the most is {MAX_PDF_PAGES}. "
            "Upload only the pages you need, such as one chapter.")


def page_count(raw: bytes, ext: str) -> int:
    """Pages Claude will read; a photo is one, and so is a PDF that can't be
    opened here (uploads are checked; an old stored one is Claude's to judge)."""
    if ext != "pdf":
        return 1
    try:
        with fitz.open(stream=raw, filetype="pdf") as doc:
            return doc.page_count
    except Exception:
        return 1


def first_pages(raw: bytes, ext: str, pages: int = SCAN_PAGES) -> bytes:
    """The PDF cut to its first pages; returned as it was if already
    short or if it can't be opened."""
    if ext != "pdf":
        return raw
    try:
        with fitz.open(stream=raw, filetype="pdf") as doc:
            if doc.page_count <= pages:
                return raw
            doc.select(list(range(pages)))
            return doc.tobytes(garbage=3, deflate=True)
    except Exception:
        return raw


def fit_test_sources(chapters, papers, max_pages: int = MAX_TEST_PAGES):
    """(chapters, papers, left_out): whole files kept in the order given until
    the page budget is spent, chapters first since the test is about them."""
    left, kept, left_out = max_pages, ([], []), 0
    for group, files in zip(kept, (chapters, papers)):
        for raw, ext in files:
            pages = page_count(raw, ext)
            if pages <= left:
                group.append((raw, ext))
                left -= pages
            else:
                left_out += 1
    return kept[0], kept[1], left_out
