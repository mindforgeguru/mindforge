import inspect


def test_fee_lists_use_the_years_own_students():
    from app.routers import admin
    for fn in (admin.get_all_fee_summaries, admin.download_pending_fees_report):
        assert "_fee_year_students(" in inspect.getsource(fn), fn.__name__
    src = inspect.getsource(admin._fee_year_students)
    assert "User.academic_year_id == year.id" in src and "year.is_current" in src
