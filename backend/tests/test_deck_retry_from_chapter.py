"""A chapter whose deck failed (or was interrupted, then swept to FAILED by
app/core/stuck_jobs.py) used to be blocked for good: POST /from-chapter handed
back the same failed deck every time. It now regenerates that deck in place."""
import inspect


def _src():
    from app.routers import presentations
    return inspect.getsource(presentations.create_from_chapter)


def test_failed_deck_is_regenerated_not_returned():
    src = _src()
    retry = src.index("PresentationStatus.FAILED")
    reuse = src.index("Idempotent")
    assert retry < reuse, "a failed deck must be handled before the reuse path"
    assert "_run_generation_job, deck_id" in src


def test_retry_claims_atomically_and_counts_toward_quota():
    src = _src()
    block = src[src.index("PresentationStatus.FAILED"):src.index("Idempotent")]
    assert "_enforce_ai_generation_quota" in block
    # Only a request that flips FAILED -> PROCESSING starts a job.
    assert "update(ChapterPresentation)" in block
    assert "ChapterPresentation.status == PresentationStatus.FAILED" in block
    assert "if claimed.rowcount:" in block


def test_retry_clears_old_slides():
    src = _src()
    block = src[src.index("PresentationStatus.FAILED"):src.index("Idempotent")]
    assert "delete(PresentationSlide)" in block
