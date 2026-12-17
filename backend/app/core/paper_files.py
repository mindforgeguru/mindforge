"""File names for a test paper (the question-paper skill's Rule 8).

Named from the grade and the paper's title, never generic, e.g.
"grade-10_refraction-of-light_test.pdf" and "..._test_answer_key.pdf", so a
teacher's downloads sort together and say what they are.
"""
import re


def slugify(s: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (s or "").lower().strip())
    return re.sub(r"^-+|-+$", "", s)


def paper_file_base(grade, title: str) -> str:
    """"grade-10_refraction-of-light_test" (no extension)."""
    chapter = slugify(title)[:80].rstrip("-") or "paper"
    if chapter.endswith("-test"):
        chapter = chapter[: -len("-test")] or "paper"
    prefix = f"grade-{grade}_" if grade else ""
    return f"{prefix}{chapter}_test"
