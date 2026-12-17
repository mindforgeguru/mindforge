"""Chapter slides follow the lecture-to-slides skill (2026-12-17). No AI calls."""
import asyncio
import json

from app.services import presentation_service as ps


def test_outline_prompt_follows_skill_and_board():
    p = ps._build_outline_prompt(10, "Computer Science", "Python Lists", "CBSE")
    for must in ("EVERYTHING in the chapter", "SAME examples", "60–75 slides",
                 "Cover slide", "Roadmap", "Two quick-check MCQ", "Closing slide",
                 "CBSE board", "NCERT", '"source"', "COPIED"):
        assert must in p, must


def test_fill_prompt_has_boxes_and_verification():
    p = ps._build_slide_fill_prompt(9, "Physics", "Light", [{"title": "A"}], "Kerala State Board")
    for must in ("one BOX", "```output", "- Answer:", "Verify everything",
                 "Kerala State Board", "simple teacher language"):
        assert must in p, must


def test_long_chapter_is_kept_whole(monkeypatch):
    outline = [{"title": f"S{i}", "key_points": ["x"], "source": "y"} for i in range(70)]

    async def fake(*a, **k):
        return json.dumps({"slides_per_period": 12, "outline": outline})

    monkeypatch.setattr(ps, "_generate_text", fake)
    plan = asyncio.run(ps.analyze_chapter(b"%PDF", "pdf", 10, "CS", "Lists", "ICSE"))
    assert len(plan["outline"]) == 70  # the old fixed grid cut the end off
    assert plan["recommended_periods"] == 6
    assert plan["recommended_periods"] * plan["slides_per_period"] >= 70
