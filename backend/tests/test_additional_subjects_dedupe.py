"""
A student's optional subjects are kept once each.

The admin's fee summary adds each listed subject's fee, while the student's
and parent's fee screens set it once. With ["economics", "economics"] saved,
the admin saw ₹30,000 owed and the family ₹25,000 for the same student
(local stack, 7 Dec 2026). Falsified: drop the de-duplication in
_check_additional_subjects and both tests fail.
"""

from app.schemas.user import AdminUserEdit, _check_additional_subjects


def test_repeated_subjects_are_kept_once_in_order():
    assert _check_additional_subjects(["economics", "ai", "economics", "ai"]) == ["economics", "ai"]


def test_admin_user_edit_drops_repeats():
    assert AdminUserEdit(additional_subjects=["economics", "economics"]).additional_subjects == ["economics"]
