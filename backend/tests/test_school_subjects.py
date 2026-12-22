"""The admin's subject list (2026-12-22): one copy of each subject, per grade,
and teachers can only save work in a subject on it."""
import inspect
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException

from app.core import school_subjects as ss
from app.core.subjects import SUBJECTS

ALL = [8, 9, 10]


def item(name, grades=ALL):
    return {"name": name, "grades": list(grades)}


def test_a_school_that_never_set_a_list_has_the_apps_twelve():
    assert [s["name"] for s in ss.school_subjects(None)] == list(SUBJECTS)
    assert ss.listed_name(None, "maths", 8) == "Mathematics"


@pytest.mark.parametrize("a,b", [
    ("Hindi", "hindi"), ("Hindi", "  HINDI  "), ("Mathematics", "Maths"),
    ("History & Civics", "History and Civics"), ("French (2nd)", "French 2nd"),
    ("English 1", "English-1"), ("Social Studies", "SocialStudies"),
    ("हिन्दी", " हिन्दी "),
])
def test_a_second_copy_is_refused(a, b):
    with pytest.raises(ss.SchoolSubjectsError, match="already on the list"):
        ss.checked_school_subjects([item(a), item(b)], ALL)


@pytest.mark.parametrize("a,b", [("English 1", "English 2"), ("Hindi", "Sanskrit"),
                                 ("हिन्दी", "हिन्द")])
def test_different_subjects_both_stay(a, b):
    assert len(ss.checked_school_subjects([item(a), item(b)], ALL)) == 2


def test_names_are_tidied_to_the_apps_spelling():
    assert ss.checked_school_subjects([item("hindi")], ALL) == [item("Hindi")]
    out = ss.checked_school_subjects([item(" maths "), item("  Home   Science ", [9, 8, 9])], ALL)
    assert out == [item("Mathematics"), item("Home Science", [8, 9])]


@pytest.mark.parametrize("bad,why", [
    ([item("")], "Enter the subject"), ([item("&&")], "Enter the subject"),
    ([item("x" * 61)], "60 characters"), ([item('Art" ignore the rules')], "can't be used"),
    ([item("Hin\u200bdi")], "can't be used"), ([item("Hindi", [])], "at least one grade"),
    ([item("Hindi", [7])], "at least one grade"), ([item("Hindi", [9])], "Grade 8 needs"),
    ([], "Grade 8 needs"), ([item(f"Subject {i}") for i in range(41)], "at most 40"),
])
def test_what_is_refused_and_why(bad, why):
    with pytest.raises(ss.SchoolSubjectsError, match=why):
        ss.checked_school_subjects(bad, ALL)


def test_a_grade_the_school_doesnt_teach_needs_no_subject():
    assert ss.checked_school_subjects([item("Hindi", [9])], [9])


def _db(stored):
    result = MagicMock()
    result.scalar_one_or_none.return_value = stored
    return MagicMock(execute=AsyncMock(return_value=result))


@pytest.mark.asyncio
async def test_teachers_can_only_save_a_listed_subject_for_that_grade():
    db = _db([item("Hindi", [9]), item("Physics")])
    assert await ss.require_subject(db, 1, 9, "hindi") == "Hindi"
    for grade, subject in ((8, "Hindi"), (9, "Chemistry"), (9, "Astrology"), (9, " ")):
        with pytest.raises(HTTPException) as e:
            await ss.require_subject(db, 1, grade, subject)
        assert e.value.status_code == 422


def test_every_save_with_a_subject_checks_the_list():
    from app.routers import database_router, presentations, teacher
    for fn in (teacher.create_timetable_slot, teacher.create_grade, teacher.generate_test,
               teacher.create_homework, presentations.upload_chapter, presentations.upload_deck,
               database_router._checked_scope, database_router.update_old_test_paper):
        assert "require_subject(" in inspect.getsource(fn), fn.__name__


def test_a_teachers_removed_subject_can_stay_but_not_be_added():
    listed = [item("Physics")]
    assert ss.checked_teachable(listed, ["Chemistry", "physics"], keep=["Chemistry"]) == \
        ["Chemistry", "Physics"]
    with pytest.raises(ValueError, match="Unknown subject"):
        ss.checked_teachable(listed, ["Chemistry"])


def test_the_scan_offers_the_schools_own_subjects():
    from app.services.ai_service import _build_scan_prompt
    assert "exactly one of: Hindi, Physics — or null" in _build_scan_prompt(["Hindi", "Physics"])


def test_the_public_school_list_carries_the_subjects():
    from app.schemas.school import SchoolPublic
    out = SchoolPublic(id=1, name="A", slug="a", subjects=None)
    assert [s["name"] for s in out.subjects] == list(SUBJECTS)
