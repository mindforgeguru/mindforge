"""Parent pushes: one per device, naming the child, only for a new absence."""
import asyncio
from types import SimpleNamespace
from unittest.mock import MagicMock

from app.core.absence_alerts import newly_absent, parent_absence_body


def test_resaving_does_not_alert_again():
    assert newly_absent([1, 2], [1, 2]) == []


def test_only_the_changed_student_is_alerted():
    assert newly_absent([1, 2, 3], [1, 2]) == [3]


def test_first_save_alerts_every_absent_student_once():
    assert newly_absent([1, 2, 2], []) == [1, 2]


def test_parent_is_told_which_child():
    assert parent_absence_body("aarav8", "2026-12-02", "1") == (
        "Your child aarav8 was marked absent on 2026-12-02 (Period 1).")


def test_a_device_listed_twice_gets_one_push(monkeypatch):
    from app.services import notification_service as ns
    fake = MagicMock()
    fake.send_each_for_multicast.return_value = SimpleNamespace(success_count=2, failure_count=0)
    monkeypatch.setattr(ns, "_init", lambda: True)
    monkeypatch.setattr(ns, "_messaging", fake, raising=False)
    asyncio.run(ns.send_to_tokens(["p", "q", "p"], "t", "b"))
    assert fake.MulticastMessage.call_args.kwargs["tokens"] == ["p", "q"]
