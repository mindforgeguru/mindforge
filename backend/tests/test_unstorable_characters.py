"""Characters Postgres can't store: NUL, and half of an emoji (2026-12-18).

One in a single answer failed every autosave and the submit, losing the good
answers with it; and echoing one back crashed the 422 into a 500 on any form.
"""
import asyncio
import json
from types import SimpleNamespace

from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel

from app.core import error_handlers as eh
from app.core.text_clean import drop_unstorable
from app.schemas.bounds import Answers


class Save(BaseModel):
    answers: Answers


def test_answers_keep_everything_but_the_bad_character():
    got = Save(answers={"1": "hel\x00lo", "2": "hi \ud83d", "3\x00": "ok"}).answers
    assert got == {"1": "hello", "2": "hi ", "3": "ok"}


def test_whole_emoji_hindi_and_line_breaks_are_untouched():
    text = "क्\u200dष 👨\u200d👩\n\ta"
    assert Save(answers={"1": text}).answers == {"1": text}


def test_a_refusal_can_always_be_written():
    exc = RequestValidationError([{"type": "x", "loc": ("body", "name"),
                                   "msg": "bad", "input": {"a\ud83d": ["b\ud83d"]}}])
    r = asyncio.run(eh.validation_error(None, exc))
    assert r.status_code == 422
    assert json.loads(r.body)["detail"][0]["input"] == {"a": ["b"]}


def test_a_bad_character_in_a_json_column_gets_the_right_message():
    exc = SimpleNamespace(orig=SimpleNamespace(pgcode="22P05", sqlstate="22P05"))
    request = SimpleNamespace(method="PUT", url=SimpleNamespace(path="/x"), headers={})
    r = asyncio.run(eh.db_value_error(request, exc))
    assert json.loads(r.body)["detail"] == eh.BAD_CHARACTER_DETAIL


def test_ai_questions_drop_it_too():
    from app.services.ai_service import _parse_questions
    raw = '[{"type":"vsa","question":"What is\\u0000 x?","answer":"y\\u0000","marks":1}]'
    q = _parse_questions(raw)[0]
    assert (q["question"], q["answer"]) == ("What is x?", "y")


def test_ai_slides_drop_it_too():
    from app.services.presentation_service import _parse_lenient_json
    assert _parse_lenient_json('[{"title":"a\\u0000b"}]') == [{"title": "ab"}]


def test_other_values_pass_through():
    assert drop_unstorable([1, None, True, 2.5]) == [1, None, True, 2.5]


def _request():
    return SimpleNamespace(method="POST", url=SimpleNamespace(path="/x"), headers={})


def test_half_an_emoji_reaching_redis_is_a_422_not_a_500():
    try:
        "\ud83d".encode()
    except UnicodeEncodeError as e:
        r = asyncio.run(eh.encode_error(_request(), e))
    assert r.status_code == 422
    assert json.loads(r.body)["detail"] == eh.BAD_CHARACTER_DETAIL


def test_our_own_encoding_bugs_stay_a_500():
    try:
        "क".encode("latin-1")
    except UnicodeEncodeError as e:
        r = asyncio.run(eh.encode_error(_request(), e))
    assert r.status_code == 500


def test_half_an_emoji_reaching_the_database_gets_the_right_message():
    class Orig(Exception):
        sqlstate = "22000"
    exc = SimpleNamespace(orig=Orig("'utf-8' codec can't encode: surrogates not allowed"))
    r = asyncio.run(eh.db_value_error(_request(), exc))
    assert json.loads(r.body)["detail"] == eh.BAD_CHARACTER_DETAIL
