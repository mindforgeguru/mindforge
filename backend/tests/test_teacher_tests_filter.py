"""Marks entry asks for offline papers only, and pages stay in a total order.

It took the newest 100 tests of any kind and filtered them, so once
auto-quizzes outnumbered them an older printed paper could not be given
marks. Ties on created_at break on id so paging can't repeat or skip a test.
"""
import inspect


def test_tests_listing_filters_by_type_and_breaks_ties():
    from app.routers import teacher
    src = inspect.getsource(teacher.get_tests)
    assert "test_type: Optional[TestType]" in src
    assert "Test.test_type == test_type" in src
    assert "Test.id.desc()" in src
