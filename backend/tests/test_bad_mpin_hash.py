"""A stored MPIN that isn't a bcrypt hash is a wrong MPIN, not a 500.

Pentest 2026-12-12: a QA account whose hash had been set to "x" by hand made
every sign-in attempt a 500 ("Invalid salt"), right MPIN or wrong.
"""

import pytest

from app.core.security import hash_mpin, verify_mpin


@pytest.mark.parametrize("stored", ["x", "", "$2b$12$short", None])
def test_non_bcrypt_hash_never_matches(stored):
    assert verify_mpin("847362", stored) is False


def test_real_hash_still_works():
    h = hash_mpin("847362")
    assert verify_mpin("847362", h) is True
    assert verify_mpin("847363", h) is False
