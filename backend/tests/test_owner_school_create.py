"""
The owner's duplicate-school error must name what the owner actually typed.

The Add School form only asks for a name; the slug is derived from it and never
shown. The 409 used to say "Choose a different slug" either way, which is
advice the owner cannot act on. These drive the real handler with only the
session faked.
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException

from app.routers.owner import create_school
from app.schemas.school import SchoolCreate


@pytest.fixture(autouse=True)
def _neutralise_select(monkeypatch):
    """conftest stubs Base, so `select(School)` raises. The session is faked, so
    the query object is irrelevant to what these tests assert."""
    import app.routers.owner as _owner

    monkeypatch.setattr(_owner, "select", lambda *a, **k: MagicMock())


def _db_with_existing_school():
    """AsyncSession stub whose lookup finds a school already there."""
    result = MagicMock()
    result.all = MagicMock(return_value=[("Greenwood Academy", "greenwood")])
    db = MagicMock()
    db.execute = AsyncMock(return_value=result)
    return db


@pytest.mark.asyncio
async def test_name_clash_tells_the_owner_to_change_the_name():
    with pytest.raises(HTTPException) as exc:
        await create_school(
            SchoolCreate(name="Greenwood Academy"),
            db=_db_with_existing_school(),
            current_owner=MagicMock(),
        )
    assert exc.value.status_code == 409
    detail = exc.value.detail
    assert "Greenwood Academy" in detail
    assert "name" in detail
    assert "slug" not in detail


@pytest.mark.asyncio
async def test_explicit_slug_clash_still_names_the_slug():
    # API callers that pass a slug chose it themselves, so the slug is the
    # thing to change.
    with pytest.raises(HTTPException) as exc:
        await create_school(
            SchoolCreate(name="Greenwood High", slug="greenwood"),
            db=_db_with_existing_school(),
            current_owner=MagicMock(),
        )
    assert exc.value.status_code == 409
    assert "'greenwood'" in exc.value.detail
    assert "slug" in exc.value.detail


@pytest.mark.asyncio
async def test_a_fresh_slug_does_not_let_a_duplicate_name_through():
    # With a slug supplied the name check used to be skipped, so the login
    # picker could list two "Greenwood Academy"s.
    with pytest.raises(HTTPException) as exc:
        await create_school(
            SchoolCreate(name="greenwood  academy", slug="greenwood-2"),
            db=_db_with_existing_school(),
            current_owner=MagicMock(),
        )
    assert exc.value.status_code == 409
    assert "Greenwood Academy" in exc.value.detail


# ── names in Indian scripts ──────────────────────────────────────────────────

def test_two_hindi_names_are_different_schools():
    from app.routers.owner import _refuse_duplicate_name, _slugify, _unique_slug
    _refuse_duplicate_name("आदर्श विद्यालय", ["सरस्वती विद्यालय"])
    assert _unique_slug(_slugify("आदर्श विद्यालय"), {"school", "school-2"}) == "school-3"
    # Vowel signs count: these are different words.
    _refuse_duplicate_name("शिला", ["शाला"])


@pytest.mark.parametrize("name", ["QA-Spaces", "qa spaces", "QА Spaces", "QA. Spaces!"])
def test_lookalike_school_names_are_refused(name):
    from app.routers.owner import _refuse_duplicate_name
    with pytest.raises(HTTPException):
        _refuse_duplicate_name(name, ["QA Spaces"])


def test_long_name_gets_a_slug_that_fits():
    from app.routers.owner import _slugify
    assert len(_slugify("a" * 200)) <= 70


def test_school_name_is_one_clean_line():
    assert SchoolCreate(name="  QA \n  Spaces ").name == "QA Spaces"
    with pytest.raises(ValueError):
        SchoolCreate(name="QA‮School")


def test_lookalike_refusal_names_the_existing_school():
    from app.routers.owner import _refuse_duplicate_name
    with pytest.raises(HTTPException) as exc:
        _refuse_duplicate_name("qa-spaces", ["QA Spaces"])
    assert "'QA Spaces'" in exc.value.detail


def test_a_slug_longer_than_its_column_is_refused():
    import pytest
    from pydantic import ValidationError
    from app.schemas.school import SchoolCreate
    base = dict(name="Sunrise School", admin_username="admin_x", admin_mpin="482913")
    assert SchoolCreate(slug="s" * 80, **base).slug == "s" * 80
    with pytest.raises(ValidationError, match="at most 80"):
        SchoolCreate(slug="s" * 81, **base)
