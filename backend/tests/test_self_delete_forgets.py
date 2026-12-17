"""Deleting your account clears your phone, email and photos (QA 2026-12-17)."""
import asyncio
import inspect
from types import SimpleNamespace

import pytest

from app.routers import auth


class _Query:
    def where(self, *a, **k):
        return self


@pytest.fixture(autouse=True)
def _plain_select(monkeypatch):
    monkeypatch.setattr(auth, "select", lambda *a, **k: _Query())


class _Result:
    def __init__(self, value):
        self._value = value

    def scalar_one_or_none(self):
        return self._value


class _DB:
    def __init__(self, profile):
        self.profile = profile

    async def execute(self, _stmt):
        return _Result(self.profile)


def test_personal_details_are_cleared_and_photos_returned():
    user = SimpleNamespace(id=1, profile_pic_url="http://x/api/media/b/u.jpg",
                           phone="9876543210", email="a@b.c")
    profile = SimpleNamespace(profile_pic_url="http://x/api/media/b/s.jpg")
    urls = asyncio.run(auth._forget_personal_details(_DB(profile), user))
    assert urls == ["http://x/api/media/b/u.jpg", "http://x/api/media/b/s.jpg"]
    assert user.phone is None and user.email is None and user.profile_pic_url is None
    assert profile.profile_pic_url is None


def test_no_profile_and_no_photo():
    user = SimpleNamespace(id=1, profile_pic_url=None, phone=None, email=None)
    assert asyncio.run(auth._forget_personal_details(_DB(None), user)) == []


def test_self_delete_forgets_both_parent_and_child():
    src = inspect.getsource(auth.delete_my_account)
    assert src.count("_forget_personal_details(") == 2
    # Files are removed only after the deletion is committed.
    assert src.index("await db.commit()") < src.index("delete_by_media_url")
