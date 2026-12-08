"""Problem-report lists are paged through by the app, so they need a total
order: reports sent in the same instant would otherwise repeat or vanish
between pages."""
import inspect


def test_admin_and_owner_report_lists_break_ties_on_id():
    from app.routers import admin, owner
    assert "FeedbackReport.id.desc()" in inspect.getsource(admin.list_feedback)
    assert "FeedbackReport.id.desc()" in inspect.getsource(owner.owner_list_feedback)
