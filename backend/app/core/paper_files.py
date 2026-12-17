"""File names for a test paper (the question-paper skill's Rule 8).

Named from the grade and the paper's title, never generic, e.g.
"grade-10_refraction-of-light_test.pdf" and "..._test_answer_key.pdf", so a
teacher's downloads sort together and say what they are.
"""
import re
import unicodedata


def slugify(s: str, *, any_script: bool = False) -> str:
    """Lower-case words joined by "-". ASCII only by default (storage keys);
    with `any_script`, letters of every script stay, vowel signs included,
    so a Hindi chapter isn't named "chapter" (2026-12-17)."""
    s = (s or "").lower().strip()
    if not any_script:
        s = re.sub(r"[^a-z0-9]+", "-", s)
    else:
        s = "".join(ch if ch.isalnum() or unicodedata.category(ch).startswith("M")
                    else "-" for ch in unicodedata.normalize("NFC", s))
        s = re.sub(r"-{2,}", "-", s)
    return re.sub(r"^-+|-+$", "", s)


def paper_file_base(grade, title: str, *, ascii_only: bool = False) -> str:
    """"grade-10_refraction-of-light_test" (no extension). The download keeps
    a Hindi title; the storage key (`ascii_only`) stays plain ASCII."""
    chapter = slugify(title, any_script=not ascii_only)[:80].rstrip("-") or "paper"
    if chapter.endswith("-test"):
        chapter = chapter[: -len("-test")] or "paper"
    prefix = f"grade-{grade}_" if grade else ""
    return f"{prefix}{chapter}_test"
