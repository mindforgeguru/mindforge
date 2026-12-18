"""Claude is the only AI provider, and it fails in plain words.

Every AI feature calls Claude and nothing else:

  generate_test_questions   teacher-built tests
  generate_mcqs_from_text   auto-quiz from slides
  presentation _generate_text  slide decks
  scan_document_metadata    database upload scan
  scan_syllabus             syllabus chapter list

Claude is faked at the lowest seam each feature calls, so key checks, time
limits, parsing and error reporting run for real. No network, no keys.

An answer is not the same as a success: an empty string or a question list
with nothing usable in it is a failure, never an empty test.
"""

import asyncio
import json
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.schemas.test import TestGenerationParams
from app.services import ai_service, presentation_service

# A scripted outcome meaning "never answers".
HANG = object()

QUESTIONS = [{"type": "mcq", "question": "What is force?",
              "options": {"A": "push", "B": "colour"}, "answer": "A"}]

META = {"grade": 8, "subject": "Physics", "chapter": "Force", "title": "Force", "summary": "s"}
EMPTY_META = {"grade": None, "subject": None, "chapter": None, "title": None, "summary": None}


def _params():
    return TestGenerationParams(title="t", grade=8, subject="Physics", chapter="Force")


@pytest.fixture
def key(monkeypatch):
    """A Claude key is configured; call key("") to unset it."""
    def set_key(value="k"):
        monkeypatch.setattr(ai_service.settings, "ANTHROPIC_API_KEY", value, raising=False)
    set_key()
    return set_key


class Recorder:
    def __init__(self, outcome):
        self.outcome = outcome
        self.calls = []

    async def run(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        if self.outcome is HANG:
            await asyncio.sleep(60)
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


def _timed(coro):
    """Run `coro`, returning (result or exception, seconds it took)."""
    async def main():
        start = time.monotonic()
        try:
            result = await coro
        except Exception as exc:  # noqa: BLE001 - returned for the test to inspect
            result = exc
        return result, time.monotonic() - start
    return asyncio.run(main())


@pytest.fixture
def limits(monkeypatch):
    """Shrink a feature's time limit to test scale."""
    def set_limit(task, seconds):
        monkeypatch.setitem(ai_service._TIME_LIMITS, task, seconds)
    return set_limit


# ── Nothing but Claude is left ───────────────────────────────────────────────


class TestOnlyClaude:
    def test_no_other_provider_code_remains(self):
        for name in ("_get_gemini_client", "_get_groq_client", "_generate_with_gemini",
                     "_generate_with_groq", "_upload_file_to_gemini",
                     "_extract_text_from_file"):
            assert not hasattr(ai_service, name), name
        assert not hasattr(presentation_service, "_gemini_call")

    def test_requirements_carry_no_other_ai_sdk(self):
        reqs = (Path(__file__).resolve().parents[1] / "requirements.txt").read_text().lower()
        for pkg in ("google-genai", "google-generativeai", "groq", "pytesseract"):
            assert pkg not in reqs, pkg
        assert "anthropic==" in reqs

    def test_default_model_is_current_opus(self):
        # Read from the source: the suite stubs app.core.config.
        config = (Path(__file__).resolve().parents[1] / "app/core/config.py").read_text()
        assert 'ANTHROPIC_MODEL: str = "claude-opus-5-5"' in config
        assert "GEMINI" not in config.replace("GEMINI_*", "") and "GROQ_API_KEY" not in config


# ── generate_test_questions ──────────────────────────────────────────────────


@pytest.fixture
def claude_tests(monkeypatch):
    rec = Recorder(QUESTIONS)
    monkeypatch.setattr(ai_service, "_generate_with_claude", rec.run)
    return rec


def _generate():
    return asyncio.run(ai_service.generate_test_questions([], [], [], _params()))


class TestGenerateTestQuestions:
    def test_success(self, key, claude_tests):
        assert _generate() == QUESTIONS
        assert len(claude_tests.calls) == 1

    def test_failure_raises_with_the_reason(self, key, claude_tests):
        claude_tests.outcome = RuntimeError("overloaded")
        with pytest.raises(RuntimeError) as exc:
            _generate()
        assert str(exc.value) == "AI question generation failed. Claude: overloaded"

    def test_missing_key_says_so_without_calling_claude(self, key, claude_tests):
        key("")
        with pytest.raises(RuntimeError) as exc:
            _generate()
        assert claude_tests.calls == []
        assert "ANTHROPIC_API_KEY is not set" in str(exc.value)

    def test_empty_question_list_is_a_failure(self, key, claude_tests):
        claude_tests.outcome = []
        with pytest.raises(RuntimeError, match="no usable questions"):
            _generate()

    def test_hanging_claude_times_out_within_the_limit(self, key, claude_tests, limits):
        limits("test", 0.2)
        claude_tests.outcome = HANG
        result, elapsed = _timed(ai_service.generate_test_questions([], [], [], _params()))
        assert isinstance(result, RuntimeError)
        assert "Claude timed out after" in str(result)
        assert elapsed < 0.6

    def test_claude_is_handed_the_timeout(self, key, claude_tests, limits):
        """The same limit goes to the SDK call, so the worker thread stops too
        instead of streaming on (and billing) after we stopped waiting."""
        limits("test", 40)
        _generate()
        assert claude_tests.calls[0][1]["timeout"] == 40


# ── generate_mcqs_from_text ──────────────────────────────────────────────────


@pytest.fixture
def claude_text(monkeypatch):
    rec = Recorder(json.dumps(QUESTIONS))
    monkeypatch.setattr(ai_service, "claude_generate", rec.run)
    return rec


def _from_text():
    return asyncio.run(ai_service.generate_mcqs_from_text("slides", _params()))


class TestGenerateMcqsFromText:
    def test_success_parses_the_answer(self, key, claude_text):
        assert [q["question"] for q in _from_text()] == ["What is force?"]

    def test_unparseable_answer_is_an_error(self, key, claude_text):
        claude_text.outcome = "Sorry, I can't help with that."
        with pytest.raises(RuntimeError, match="AI question generation failed"):
            _from_text()

    def test_empty_answer_is_an_error(self, key, claude_text):
        claude_text.outcome = ""
        with pytest.raises(RuntimeError, match="empty response"):
            _from_text()

    def test_missing_key(self, key, claude_text):
        key("")
        with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
            _from_text()
        assert claude_text.calls == []

    def test_hang_times_out_and_passes_the_sdk_timeout(self, key, claude_text, limits):
        limits("quiz", 0.2)
        claude_text.outcome = HANG
        result, elapsed = _timed(ai_service.generate_mcqs_from_text("slides", _params()))
        assert "timed out after" in str(result)
        assert elapsed < 0.6
        assert claude_text.calls[0][1]["timeout"] == 0.2


# ── presentation _generate_text ──────────────────────────────────────────────


def _deck_text():
    return asyncio.run(presentation_service._generate_text(b"%PDF", "pdf", "prompt"))


class TestPresentationGenerateText:
    def test_success(self, key, claude_text):
        claude_text.outcome = "claude text"
        assert _deck_text() == "claude text"
        assert claude_text.calls[0][1]["files"] == [(b"%PDF", "pdf")]

    def test_failure_raises_a_plain_reason(self, key, claude_text):
        claude_text.outcome = TimeoutError("timed out after 900s")
        with pytest.raises(RuntimeError, match="Claude timed out after 900s"):
            _deck_text()

    def test_missing_key_is_shown_to_the_teacher_as_a_setup_problem(self, key):
        key("")
        with pytest.raises(RuntimeError) as exc:
            _deck_text()
        reason = presentation_service._friendly_failure_reason(exc.value)
        assert "school admin" in reason and "API" not in reason

    def test_empty_text_is_an_error(self, key, claude_text):
        claude_text.outcome = "  "
        with pytest.raises(ValueError, match="empty response"):
            _deck_text()

    def test_slide_fill_runs_at_medium_effort(self, key, claude_text):
        # Medium since 2026-12-17: the slides skill has outputs worked out.
        claude_text.outcome = json.dumps([{"title": "A", "body_md": "- x"}])
        slides = asyncio.run(presentation_service.generate_slides(
            8, "Physics", "Force", [{"title": "A"}]))
        assert slides[0]["title"] == "A"
        assert claude_text.calls[0][1]["effort"] == "medium"

    def test_deck_hang_times_out(self, key, claude_text, limits):
        limits("deck", 0.2)
        claude_text.outcome = HANG
        result, elapsed = _timed(presentation_service._generate_text(b"%PDF", "pdf", "p"))
        assert isinstance(result, RuntimeError) and "timed out" in str(result)
        assert elapsed < 0.6

    @pytest.mark.parametrize("raw, words", [
        ("timed out after 300s", "too long"),
        ("too many AI requests at once (Anthropic rate limit). Try again in a minute", "busy"),
        ("the Anthropic account is out of credit. Add credit at console.anthropic.com", "school admin"),
        ("Claude declined this request (its safety filter stopped it).", "declined"),
    ])
    def test_friendly_reasons(self, raw, words):
        assert words in presentation_service._friendly_failure_reason(RuntimeError(raw))


# ── Document and syllabus scans ──────────────────────────────────────────────


class TestScans:
    def test_metadata_success_reads_the_file_at_low_effort(self, key, claude_text):
        claude_text.outcome = "```json\n" + json.dumps(META) + "\n```"
        assert asyncio.run(ai_service.scan_document_metadata(b"%PDF", "pdf")) == META
        kwargs = claude_text.calls[0][1]
        assert kwargs["files"] == [(b"%PDF", "pdf")] and kwargs["effort"] == "low"

    def test_metadata_failure_returns_empty_metadata(self, key, claude_text):
        claude_text.outcome = RuntimeError("down")
        assert asyncio.run(ai_service.scan_document_metadata(b"%PDF", "pdf")) == EMPTY_META

    def test_metadata_non_object_returns_empty_metadata(self, key, claude_text):
        claude_text.outcome = "[1, 2]"
        assert asyncio.run(ai_service.scan_document_metadata(b"%PDF", "pdf")) == EMPTY_META

    def test_metadata_no_key_calls_nothing(self, key, claude_text):
        key("")
        assert asyncio.run(ai_service.scan_document_metadata(b"%PDF", "pdf")) == EMPTY_META
        assert claude_text.calls == []

    def test_syllabus_success(self, key, claude_text):
        claude_text.outcome = '["Force", "Pressure", ""]'
        assert asyncio.run(ai_service.scan_syllabus(b"%PDF", "pdf", 8, "Physics")) == ["Force", "Pressure"]

    def test_syllabus_failure_returns_empty(self, key, claude_text):
        claude_text.outcome = RuntimeError("down")
        assert asyncio.run(ai_service.scan_syllabus(b"%PDF", "pdf", 8, "Physics")) == []

    def test_scan_hang_gives_up_within_the_limit(self, key, claude_text, limits):
        limits("scan", 0.2)
        claude_text.outcome = HANG
        result, elapsed = _timed(ai_service.scan_document_metadata(b"%PDF", "pdf"))
        assert result == EMPTY_META
        assert elapsed < 0.6


# ── The Claude request itself ────────────────────────────────────────────────


class FakeStream:
    def __init__(self, msg):
        self.msg = msg

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def get_final_message(self):
        return self.msg


def _msg(stop_reason="end_turn", blocks=None):
    blocks = blocks if blocks is not None else [SimpleNamespace(type="text", text="hi")]
    return SimpleNamespace(stop_reason=stop_reason, content=blocks)


@pytest.fixture
def fake_client(monkeypatch):
    rec = SimpleNamespace(kwargs=None, msg=_msg())

    def stream(**kwargs):
        rec.kwargs = kwargs
        return FakeStream(rec.msg)

    client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(stream=stream)))
    client.with_options = lambda **kw: client
    monkeypatch.setattr(ai_service, "_get_anthropic_client", lambda: client)
    return rec


def _stream(effort="high"):
    return ai_service._claude_stream_text([{"type": "text", "text": "p"}], 1000, effort, 5)


class TestClaudeRequest:
    def test_request_shape(self, fake_client, monkeypatch):
        monkeypatch.setattr(ai_service.settings, "ANTHROPIC_MODEL", "claude-opus-5-5", raising=False)
        assert _stream("low") == "hi"
        kw = fake_client.kwargs
        assert kw["model"] == "claude-opus-5-5"
        assert kw["thinking"] == {"type": "adaptive"}
        assert kw["output_config"] == {"effort": "low"}
        assert kw["timeout"] == 5
        # A safety-filter decline is retried on another Claude model.
        assert kw["fallbacks"] == "default"
        assert "server-side-fallback-2026-07-01" in kw["betas"]
        assert "files-api-2025-04-14" in kw["betas"]
        assert "temperature" not in kw

    def test_no_server_fallback_for_models_without_it(self, fake_client, monkeypatch):
        monkeypatch.setattr(ai_service.settings, "ANTHROPIC_MODEL", "claude-haiku-5-5", raising=False)
        _stream()
        assert "fallbacks" not in fake_client.kwargs
        assert fake_client.kwargs["betas"] == ["files-api-2025-04-14"]

    def test_refusal_is_a_clear_error(self, fake_client):
        fake_client.msg = _msg("refusal", [])
        with pytest.raises(ValueError, match="declined"):
            _stream()

    def test_cut_off_answer_is_a_clear_error(self, fake_client):
        fake_client.msg = _msg("max_tokens")
        with pytest.raises(ValueError, match="cut off"):
            _stream()

    def test_only_text_after_a_fallback_switch_is_the_answer(self, fake_client):
        fake_client.msg = _msg(blocks=[
            SimpleNamespace(type="thinking", thinking=""),
            SimpleNamespace(type="text", text='[{"partial'),
            SimpleNamespace(type="fallback"),
            SimpleNamespace(type="text", text="[1]"),
        ])
        assert _stream() == "[1]"

    def test_unsupported_file_type_is_refused_before_upload(self):
        with pytest.raises(ValueError, match="unsupported MIME type"):
            ai_service._upload_file_to_claude(b"BM..", "bmp")


# ── claude_error_reason: plain words for each kind of failure ────────────────


class _APIError(Exception):
    pass


class _Status(_APIError):
    def __init__(self, msg="", status_code=400):
        super().__init__(msg)
        self.status_code = status_code


class _Conn(_APIError):
    pass


FAKE_ANTHROPIC = SimpleNamespace(
    APIError=_APIError,
    APIStatusError=_Status,
    AuthenticationError=type("AuthenticationError", (_Status,), {}),
    PermissionDeniedError=type("PermissionDeniedError", (_Status,), {}),
    NotFoundError=type("NotFoundError", (_Status,), {}),
    RateLimitError=type("RateLimitError", (_Status,), {}),
    BadRequestError=type("BadRequestError", (_Status,), {}),
    APIConnectionError=_Conn,
    APITimeoutError=type("APITimeoutError", (_Conn,), {}),
)


class TestClaudeErrorReason:
    @pytest.fixture(autouse=True)
    def fake_sdk(self, monkeypatch):
        monkeypatch.setattr(ai_service, "anthropic", FAKE_ANTHROPIC)

    @pytest.mark.parametrize("exc, words", [
        (FAKE_ANTHROPIC.AuthenticationError("401"), "key was rejected"),
        (FAKE_ANTHROPIC.PermissionDeniedError("403"), "isn't allowed"),
        (FAKE_ANTHROPIC.NotFoundError("404"), "ANTHROPIC_MODEL"),
        (FAKE_ANTHROPIC.RateLimitError("429"), "rate limit"),
        (FAKE_ANTHROPIC.BadRequestError("Your credit balance is too low"), "out of credit"),
        (FAKE_ANTHROPIC.BadRequestError("bad field"), "rejected the request: bad field"),
        (FAKE_ANTHROPIC.APITimeoutError("t"), "timed out"),
        (FAKE_ANTHROPIC.APIConnectionError("c"), "couldn't reach Anthropic"),
        (_Status("overloaded", status_code=529), "overloaded or down"),
        (TimeoutError("timed out after 170s"), "Claude timed out after 170s"),
        (ValueError("returned no usable questions"), "returned no usable questions"),
    ])
    def test_reason(self, exc, words):
        assert words in ai_service.claude_error_reason(exc)

    def test_works_when_the_sdk_is_stubbed(self, monkeypatch):
        monkeypatch.setattr(ai_service, "anthropic", SimpleNamespace())
        assert ai_service.claude_error_reason(RuntimeError("boom")) == "boom"
