"""A second tap must not start a second paid AI job (QA 2026-12-19).

Generate Test and the chapter upload for slides both ran twice when tapped
twice: the app disabled its button only on the next redraw, and the server
treated the two requests as separate jobs. The AI call is faked here.
"""
import asyncio
from types import SimpleNamespace

from fastapi import HTTPException

from app.routers import presentations, teacher


async def _listed(db, school_id, grade, subject):
    """Stands in for the check against the school's subject list."""
    return subject


class _Redis:
    def __init__(self):
        self.held = set()

    async def rate_limit(self, *a, **k):
        return False

    async def consume_idempotency_key(self, key, ttl_seconds=60):
        if key in self.held:
            return False
        self.held.add(key)
        return True

    async def release_idempotency_key(self, key):
        self.held.discard(key)


class _DB:
    async def commit(self):
        pass


def _run(monkeypatch, requests, gap=0.0):
    """Send [requests] together; returns (paid calls, status of each)."""
    calls = []

    async def offered(*a, **k):
        return None

    async def board(*a, **k):
        return "ICSE"

    async def slow_ai(*a, **k):
        calls.append(1)
        await asyncio.sleep(0.05)
        raise RuntimeError("stop here")  # → 503, the first request's own answer

    monkeypatch.setattr(teacher, "require_grade_offered", offered)
    monkeypatch.setattr(teacher, "require_subject", _listed)
    monkeypatch.setattr(teacher, "school_board", board)
    monkeypatch.setattr(teacher, "redis_manager", _Redis())
    monkeypatch.setattr(teacher.ai_service, "generate_test_questions", slow_ai)

    async def one(i, title):
        await asyncio.sleep(i * gap)
        try:
            await teacher.generate_test(
                title=title, grade=9, subject="Mathematics", chapter="Ch 1",
                test_type="online", mcq_count=1, fill_blank_count=0,
                true_false_count=0, match_following_count=0, vsa_count=0,
                short_answer_count=0, long_answer_count=0, diagram_count=0,
                include_numericals=False, time_limit_minutes=None,
                use_database=False, instructions="", src_pct_p=20, src_pct_e=20,
                src_pct_np=20, src_pct_ne=20, src_pct_ai=20, source_files=[],
                db=_DB(), current_teacher=SimpleNamespace(id=1, school_id=1))
        except HTTPException as e:
            return e.status_code

    async def all_():
        return await asyncio.gather(*(one(i, t) for i, t in enumerate(requests)))

    statuses = asyncio.run(all_())
    return len(calls), statuses


def test_a_double_tap_makes_one_test(monkeypatch):
    paid, statuses = _run(monkeypatch, ["Algebra", "Algebra"])
    assert paid == 1
    assert sorted(statuses) == [409, 503]


def test_two_different_tests_can_be_made_together(monkeypatch):
    paid, statuses = _run(monkeypatch, ["Algebra", "Geometry"])
    assert paid == 2 and statuses == [503, 503]


def test_trying_again_after_a_failure_is_allowed(monkeypatch):
    paid, statuses = _run(monkeypatch, ["Algebra", "Algebra"], gap=0.2)
    assert paid == 2 and statuses == [503, 503]


def _upload(monkeypatch, files, broken_storage=False):
    redis, stored, jobs = _Redis(), [], []

    class _SavingDB(_DB):
        def add(self, row):
            row.id = 1

    async def offered(*a, **k):
        return None

    async def store(bucket, key, data, kind):
        if broken_storage:
            raise RuntimeError("down")
        stored.append(key)

    monkeypatch.setattr(presentations, "require_grade_offered", offered)
    monkeypatch.setattr(presentations, "require_subject", _listed)

    async def _free(*a):  # the one-deck-per-chapter check has its own tests
        return None
    monkeypatch.setattr(presentations, "require_free_chapter", _free)
    monkeypatch.setattr(presentations, "ChapterPresentation",
                        lambda **k: SimpleNamespace(**k))
    monkeypatch.setattr(presentations, "PresentationStatus", SimpleNamespace(
        PROCESSING=SimpleNamespace(value="PROCESSING")))
    monkeypatch.setattr(presentations, "redis_manager", redis)
    monkeypatch.setattr(presentations, "validate_document", lambda *a, **k: "pdf")
    monkeypatch.setattr(presentations, "reject_if_oversize", lambda *a, **k: None)
    monkeypatch.setattr(presentations, "_require_teacher_or_admin", lambda u: None)
    monkeypatch.setattr(presentations.storage_service, "upload_file", store)

    class _File:
        filename = "c.pdf"

        def __init__(self, data):
            self.data = data

        async def read(self):
            return self.data

    def send(data):
        try:
            asyncio.run(presentations.upload_chapter(
                background_tasks=SimpleNamespace(add_task=lambda *a: jobs.append(a)),
                grade=9, subject="Mathematics", chapter_name="Ch 1",
                file=_File(data), db=_SavingDB(),
                current_user=SimpleNamespace(id=1, school_id=1)))
        except HTTPException as e:
            return e.status_code
        return 202

    return [send(f) for f in files], len(stored), len(jobs)


def test_the_same_chapter_twice_makes_one_deck(monkeypatch):
    statuses, stored, jobs = _upload(monkeypatch, [b"a", b"a"])
    assert statuses == [202, 409] and stored == 1 and jobs == 1


def test_a_different_pdf_is_a_different_deck(monkeypatch):
    statuses, _, jobs = _upload(monkeypatch, [b"a", b"b"])
    assert statuses == [202, 202] and jobs == 2


def test_a_failed_store_lets_the_teacher_try_again(monkeypatch):
    statuses, _, jobs = _upload(monkeypatch, [b"a", b"a"], broken_storage=True)
    assert statuses == [502, 502] and jobs == 0
