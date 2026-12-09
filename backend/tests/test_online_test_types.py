"""Online tests are marked by the app, which can't mark match-the-following or
written answers. Matching was offered on the online form: it showed as a bare
text box with no columns and scored 0 even when answered perfectly (found
2026-12-09: a perfect paper scored 1/4). Those types are now paper-only."""
import asyncio
import types

import pytest
from fastapi import HTTPException


def _call(monkeypatch, test_type, **counts):
    from app.routers import teacher

    async def _offered(*a, **k):
        return None
    monkeypatch.setattr(teacher, "require_grade_offered", _offered)
    kw = dict(mcq_count=1, fill_blank_count=0, true_false_count=0,
              match_following_count=0, vsa_count=0, short_answer_count=0,
              long_answer_count=0, diagram_count=0)
    kw.update(counts)
    return asyncio.run(teacher.generate_test(
        title="t", grade=8, subject="Mathematics", chapter="", test_type=test_type,
        include_numericals=False, time_limit_minutes=None, use_database=False,
        src_pct_p=20, src_pct_e=20, src_pct_np=20, src_pct_ne=20, src_pct_ai=20,
        source_files=[], db=object(),
        current_teacher=types.SimpleNamespace(id=1, school_id=1), **kw))


@pytest.mark.parametrize("field", ["match_following_count", "short_answer_count",
                                   "long_answer_count", "diagram_count"])
def test_online_refuses_types_it_cannot_mark(monkeypatch, field):
    with pytest.raises(HTTPException) as e:
        _call(monkeypatch, "online", **{field: 2})
    assert e.value.status_code == 422
    assert "offline test" in e.value.detail


def test_offline_still_takes_them():
    import inspect
    from app.routers import teacher
    src = inspect.getsource(teacher.generate_test)
    # The refusal is scoped to online tests only.
    assert 'if test_type == "online" and (match_following_count' in src
