"""Teacher and admin broadcast lists come a page at a time.

Load test 2026-12-12: with 15,000 broadcasts both lists sent all of them —
16 MB on every open. They now take skip/limit, 200 newest first.
"""

import inspect

import pytest

from app.routers.admin import admin_list_broadcasts
from app.routers.teacher import list_teacher_broadcasts
from app.services.broadcast_service import BROADCAST_PAGE_SIZE


@pytest.mark.parametrize("endpoint", [admin_list_broadcasts, list_teacher_broadcasts])
def test_list_is_paged_at_200(endpoint):
    params = inspect.signature(endpoint).parameters
    limit = params["limit"].default
    skip = params["skip"].default
    assert BROADCAST_PAGE_SIZE == 200
    assert limit.default == BROADCAST_PAGE_SIZE
    assert any(getattr(m, "le", None) == BROADCAST_PAGE_SIZE for m in limit.metadata)
    assert skip.default == 0
    assert any(getattr(m, "ge", None) == 0 for m in skip.metadata)


@pytest.mark.parametrize("endpoint", [admin_list_broadcasts, list_teacher_broadcasts])
def test_query_orders_newest_first_and_pages(endpoint):
    src = inspect.getsource(endpoint)
    assert "Broadcast.created_at.desc(), Broadcast.id.desc()" in src
    assert ".offset(skip).limit(limit)" in src
