"""Students must not see their admin's username on manual XP adjustments."""
from datetime import datetime, timezone

from app.models.xp import XPReason
from app.schemas.xp import XPTransactionResponse


def _row(reason, description):
    return XPTransactionResponse(
        id=1, student_id=2, amount=50, reason=reason,
        description=description, created_at=datetime.now(timezone.utc))


def test_old_rows_lose_the_admin_name():
    r = _row(XPReason.MANUAL_ADJUSTMENT, "[sunrise_admin] Helped at sports day")
    assert r.description == "School admin: Helped at sports day"


def test_new_rows_get_the_label():
    r = _row(XPReason.MANUAL_ADJUSTMENT, "Helped at sports day")
    assert r.description == "School admin: Helped at sports day"


def test_other_reasons_untouched():
    r = _row(XPReason.MANUAL_ADJUSTMENT, None)
    assert r.description is None
    other = next(x for x in XPReason if x != XPReason.MANUAL_ADJUSTMENT)
    assert _row(other, "[x] y").description == "[x] y"


def test_label_added_once_when_validated_again():
    from app.schemas.xp import StudentXPDetails
    row = _row(XPReason.MANUAL_ADJUSTMENT, "[a] Quiz help")
    d = StudentXPDetails(
        student_id=2, total_xp=50, current_level=1, current_level_title="N",
        xp_into_level=50, xp_for_next_level=100, next_level_xp_required=150,
        next_level=2, next_level_title="M", selected_theme=None,
        recent_transactions=[row])
    assert d.recent_transactions[0].description == "School admin: Quiz help"
