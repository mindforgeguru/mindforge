"""Which of a teacher's chapter PDFs a generated test is built from.

The chapter was matched with `name ILIKE '%<chapter>%'`: "Chapter 1" also took
Chapter 10, 11 and 12 (up to three files went to the AI), and a "%" or "_" in
the name matched anything. An exact name (case aside) wins; only when there is
none does a "contains" match apply, with the wildcards taken literally.
"""
from sqlalchemy import func


def escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def exact_chapter(column, chapter: str):
    return func.lower(func.trim(column)) == chapter.strip().lower()


def chapter_contains(column, chapter: str):
    return column.ilike(f"%{escape_like(chapter.strip())}%", escape="\\")
