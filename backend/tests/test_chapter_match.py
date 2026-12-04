import inspect

from sqlalchemy import Column, Integer, MetaData, String, Table, select
from sqlalchemy.dialects import postgresql

from app.core.chapter_match import chapter_contains, escape_like, exact_chapter

_t = Table("chapter_documents", MetaData(), Column("id", Integer), Column("chapter_name", String))


def _sql(cond):
    return str(select(_t.c.id).where(cond).compile(
        dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}))


def test_wildcards_are_literal():
    assert escape_like("50%_off\\") == "50\\%\\_off\\\\"
    sql = _sql(chapter_contains(_t.c.chapter_name, " 50% "))
    assert "ILIKE" in sql and "ESCAPE" in sql


def test_exact_match_ignores_case_and_spaces():
    sql = _sql(exact_chapter(_t.c.chapter_name, "  Chapter 1 "))
    assert "lower(trim(chapter_documents.chapter_name)) = 'chapter 1'" in sql


def test_generation_prefers_the_exact_chapter():
    from app.routers import teacher
    src = inspect.getsource(teacher.generate_test)
    assert src.index("exact_chapter(") < src.index("chapter_contains(")
    assert ".ilike(f\"%{chapter}%\")" not in src
