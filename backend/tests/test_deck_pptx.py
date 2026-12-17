"""A chapter deck downloads as a PowerPoint in the slides skill's look, each
box flying in on its own click (the skill's Fly In), named from the grade
and chapter."""
import asyncio
import io
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from pptx import Presentation

from app.models.presentation import PresentationStatus
from app.models.user import UserRole
from app.routers import presentations as pr
from app.services.deck_pptx import (
    build_deck_pptx, deck_file_name, fly_in_timing, layout, slide_blocks,
)

SLIDES = [
    {"title": "Cubes and Cube Roots", "body_md": "- Chapter 5\n- Grade 8",
     "speaker_notes": "Welcome."},
    {"title": "Property 1", "body_md": (
        "- Cubes of **even** numbers are even.\n"
        "```\n2³ = 8\n3³ = 27\n```\n"
        "```output\n8 is even\n```\n"
        "- Q: Is 7³ even?\n- Answer: No, 343 is odd."),
     "speaker_notes": "Ask the class first."},
    {"title": "Ladder", "body_md": (
        "- Divide by 2 until you cannot.\n"
        "- Then divide by 3 until you reach 1.\n"
        "- Count how many times each prime appears.\n"
        "- Group the equal factors in threes.\n"
        "```\n2 | 3456\n2 | 1728\n2 | 864\n2 | 432\n2 | 216\n2 | 108\n"
        "2 | 54\n3 | 27\n3 | 9\n3 | 3\n  | 1\n```\n"
        "- So 3456 = 2⁷ × 3³.")},
    {"title": "Thank You", "body_md": "- Homework: Exercise 5", "speaker_notes": ""},
]


def _deck():
    data = build_deck_pptx(SLIDES, grade=8, subject="Mathematics",
                           chapter="Cubes and Cube Roots", school_name="Test School")
    return Presentation(io.BytesIO(data))


def test_file_name_follows_the_skill():
    assert deck_file_name(8, "Cubes and Cube Roots") == \
        "grade-8_cubes-and-cube-roots_presentation.pptx"
    assert deck_file_name(None, "!!!") == "chapter_presentation.pptx"


def test_boxes_match_the_app():
    kinds = [b["kind"] for b in slide_blocks(SLIDES[1]["body_md"])]
    assert kinds == ["point", "code", "output", "point", "answer"]


def test_one_click_per_box_and_still_ends():
    prs = _deck()
    assert len(prs.slides) == 4
    clicks = [s._element.xml.count('nodeType="clickEffect"') for s in prs.slides]
    # Cover and closing still; every box of a content slide is its own click.
    assert clicks == [0, 5, 6, 0]
    xml = prs.slides[1]._element.xml
    assert 'presetID="2"' in xml and 'presetSubtype="4"' in xml and 'dur="500"' in xml


def test_skill_look_and_notes():
    prs = _deck()
    assert prs.slide_width == 12192000  # 16:9
    xml = prs.slides[1]._element.xml
    for colour in ("FBF8F1", "EAF1FB", "1E2738", "E3F2E8", "F2B134", "1B2A41"):
        assert colour in xml, colour
    assert 'typeface="Rubik"' in xml and 'typeface="Nunito Sans"' in xml
    assert 'typeface="JetBrains Mono"' in xml and 'pitchFamily="49"' in xml
    assert prs.slides[0].background.fill.fore_color.rgb == (0x1B, 0x2A, 0x41)
    assert prs.slides[1].notes_slide.notes_text_frame.text == "Ask the class first."
    # Bold markdown comes out as a bold run, not asterisks.
    assert "**" not in xml
    assert not prs.slides[3].has_notes_slide or \
        prs.slides[3].notes_slide.notes_text_frame.text == ""


def test_tall_ladder_goes_in_a_right_column():
    blocks = slide_blocks(SLIDES[2]["body_md"])
    pt, places = layout(blocks)
    assert pt == 20
    lefts = [p[0] for p in places]
    ladder = 4
    assert lefts[ladder] > lefts[0]  # ladder on the right
    assert len({lefts[i] for i in range(len(blocks)) if i != ladder}) == 1


def test_everything_stays_on_the_slide():
    prs = _deck()
    for s in prs.slides:
        for sh in s.shapes:
            assert sh.top + sh.height <= prs.slide_height


def test_no_boxes_no_timing():
    assert fly_in_timing([]) is None


# ── The route ───────────────────────────────────────────────────────────────

class _Result:
    def __init__(self, value):
        self._value = value

    def scalar_one_or_none(self):
        return self._value

    def scalars(self):
        return SimpleNamespace(all=lambda: self._value)


class _DB:
    def __init__(self, *results):
        self.results = list(results)

    async def execute(self, _stmt):
        return _Result(self.results.pop(0))


def _user(role=UserRole.teacher):
    return SimpleNamespace(id=1, role=role, school_id=5)


class _Q:
    """Stands in for select(...): the fake DB ignores the statement."""
    def __getattr__(self, _name):
        return lambda *a, **k: self


@pytest.fixture(autouse=True)
def _no_sql(monkeypatch):
    monkeypatch.setattr(pr, "select", lambda *a, **k: _Q())


def _get(db, user=None):
    return asyncio.run(pr.download_presentation_pptx(153, db=db, current_user=user or _user()))


def test_route_sends_the_file():
    pres = SimpleNamespace(status=PresentationStatus.READY, school_id=5, grade=8,
                           subject="Mathematics", chapter_name="Cubes and Cube Roots")
    rows = [SimpleNamespace(title=s["title"], body_md=s["body_md"],
                            speaker_notes=s.get("speaker_notes", "")) for s in SLIDES]
    r = _get(_DB(pres, rows, "Test School"))
    assert r.media_type.endswith("presentationml.presentation")
    assert 'filename="grade-8_cubes-and-cube-roots_presentation.pptx"' in \
        r.headers["content-disposition"]
    assert len(Presentation(io.BytesIO(r.body)).slides) == 4


def test_route_refuses_missing_unready_empty_and_students():
    with pytest.raises(HTTPException) as e:
        _get(_DB(None))
    assert e.value.status_code == 404
    busy = SimpleNamespace(status=PresentationStatus.PROCESSING, school_id=5)
    with pytest.raises(HTTPException) as e:
        _get(_DB(busy))
    assert e.value.status_code == 409
    ready = SimpleNamespace(status=PresentationStatus.READY, school_id=5)
    with pytest.raises(HTTPException) as e:
        _get(_DB(ready, []))
    assert e.value.status_code == 409
    with pytest.raises(HTTPException) as e:
        _get(_DB(), _user(UserRole.student))
    assert e.value.status_code == 403
