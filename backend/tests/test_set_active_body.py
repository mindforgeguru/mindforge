"""PATCH /admin/users/{id}/active needs a real true/false (fuzz sweep 2026-12-12).

{} and {"is_active": null} reached the database as is_active=NULL: a NOT NULL
violation and a 500, after the handler had treated the null as "deactivate".
"""

import pytest
from pydantic import ValidationError

from app.schemas.user import UserUpdate


@pytest.mark.parametrize("body", [{}, {"is_active": None}, {"is_active": "maybe"}, {"is_active": []}])
def test_missing_or_null_is_refused(body):
    with pytest.raises(ValidationError):
        UserUpdate(**body)


@pytest.mark.parametrize("value", [True, False])
def test_true_and_false_accepted(value):
    assert UserUpdate(is_active=value).is_active is value
