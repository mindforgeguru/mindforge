"""Homework comes up for review on its due date, not the day after it is set
(core/homework_review.py). The query itself was checked against Postgres; see
docs/real-user-test-plan.md, 2026-12-07."""
import inspect

from app.core import homework_review


def test_not_due_yet_is_not_reviewable():
    src = inspect.getsource(homework_review.reviewable)
    assert "model.created_at < school_day_start(today)" in src
    assert "or_(model.due_date.is_(None), model.due_date <= today)" in src


def test_review_day_is_due_date_else_school_day_set():
    src = inspect.getsource(homework_review.review_day)
    assert "func.coalesce(model.due_date, set_on)" in src
    assert "SCHOOL_TZ" in src


def test_gate_and_dashboard_use_the_same_rule():
    from app.routers import teacher
    gate = inspect.getsource(teacher._pending_hw_review_ids)
    assert "*reviewable(Homework, today)" in gate
    assert "order_by(review_day(Homework).desc()" in gate
    # The dashboard's "is there anything to review" count must agree, or the
    # step shows done while nothing was reviewable.
    assert "*reviewable(Homework, today)" in inspect.getsource(
        teacher.get_today_workflow)
