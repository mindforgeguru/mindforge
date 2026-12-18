"""A Claude call nobody waits for must stop, and half an answer is not an
answer (QA 2026-12-18, found with a fake slow server). Nothing here calls
Claude: the client is a stand-in."""
import asyncio
import threading
from types import SimpleNamespace

import pytest

from app.services import ai_service as ai


class Refused(Exception):
    status_code = 529


class TimedOut(Exception):
    pass


@pytest.fixture
def claude(monkeypatch):
    """`claude.plan` holds one outcome per call: an exception or a message."""
    rec = SimpleNamespace(plan=[], calls=0, options=None)

    class Stream:
        def __init__(self, out):
            self.out = out

        def __enter__(self):
            if isinstance(self.out, Exception):
                raise self.out
            return self

        def __exit__(self, *a):
            return False

        def get_final_message(self):
            return self.out() if callable(self.out) else self.out

    def stream(**kw):
        rec.calls += 1
        return Stream(rec.plan.pop(0))

    client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(stream=stream)))

    def with_options(**kw):
        rec.options = kw
        return client
    client.with_options = with_options
    monkeypatch.setattr(ai, "_get_anthropic_client", lambda: client)
    monkeypatch.setattr(ai, "anthropic",
                        SimpleNamespace(APIStatusError=Refused, APITimeoutError=TimedOut))
    monkeypatch.setattr(ai.time, "sleep", lambda s: None)
    return rec


def _msg(text="ok", stop="end_turn"):
    return SimpleNamespace(stop_reason=stop,
                           content=[SimpleNamespace(type="text", text=text)])


def _call(switch=None):
    return ai._claude_stream_text([], 100, "low", 5, switch)


def test_a_busy_refusal_is_retried_and_then_works(claude):
    claude.plan = [Refused(), Refused(), _msg()]
    assert _call() == "ok" and claude.calls == 3
    assert claude.options == {"max_retries": 0}  # the SDK's own are off


def test_it_gives_up_after_three_tries(claude):
    claude.plan = [Refused()] * 4
    with pytest.raises(Refused):
        _call()
    assert claude.calls == 3


def test_a_timeout_is_never_repeated(claude):
    claude.plan = [TimedOut(), _msg()]
    with pytest.raises(TimedOut):
        _call()
    assert claude.calls == 1


def test_no_retry_once_nobody_waits(claude):
    switch = ai._StopSwitch()
    switch.stop()
    claude.plan = [Refused(), _msg()]
    with pytest.raises(Refused):
        _call(switch)
    assert claude.calls == 1


def test_half_an_answer_is_an_error(claude):
    claude.plan = [_msg("[{", stop=None)]
    with pytest.raises(ConnectionError, match="dropped partway"):
        _call()
    assert claude.calls == 1


def test_the_time_limit_hangs_up(claude, monkeypatch):
    hung_up = threading.Event()
    monkeypatch.setattr(ai._StopSwitch, "stop", lambda self: hung_up.set())
    monkeypatch.setitem(ai._TIME_LIMITS, "test", 0.2)

    def slow():
        hung_up.wait(5)
        return _msg()
    claude.plan = [slow]
    with pytest.raises(TimeoutError):
        asyncio.run(ai._with_time_limit(
            "test", lambda t: ai._stream_in_thread([], 100, "low", t)))
    assert hung_up.is_set()


def test_the_app_waits_longer_than_the_server():
    assert ai._TIME_LIMITS["test"] < 300  # api_client.dart generateTest


def test_a_full_paper_keeps_its_spare_questions():
    import inspect
    from app.core.paper_choices import SPARES, generated_count
    from app.routers import teacher
    src = inspect.getsource(teacher.generate_test)
    assert "sum(SPARES.values())" in src and "2 if include_numericals" in src
    assert teacher.MAX_QUESTIONS_PER_TEST == 60  # user decision 2026-12-18
    # 60 asked for, 10 short and 5 long among them.
    written = 45 + generated_count("short_answer", 10) + generated_count("long_answer", 5)
    assert written == 63 <= teacher.MAX_QUESTIONS_PER_TEST + sum(SPARES.values())


@pytest.mark.parametrize("error", [TimeoutError, ai.AnswerTooLong])
def test_too_long_reaches_the_route_as_such(monkeypatch, error):
    # generate_test tells "too long" from "unavailable" by the cause.
    async def late(*a, **k):
        raise error("too long")
    monkeypatch.setattr(ai.settings, "ANTHROPIC_API_KEY", "x", raising=False)
    monkeypatch.setattr(ai, "_with_time_limit", late)
    with pytest.raises(RuntimeError) as e:
        asyncio.run(ai.generate_test_questions([], [], [], None))
    assert isinstance(e.value.__cause__, error)


def test_the_length_limit_has_its_own_error(claude):
    claude.plan = [_msg("[{", stop="max_tokens")]
    with pytest.raises(ai.AnswerTooLong, match="cut off"):
        _call()
