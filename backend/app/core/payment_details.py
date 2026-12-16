"""Where families send fees: the checks a payment option must pass.

A mistyped IFSC or UPI ID sends a parent's money nowhere (or somewhere else),
so the formats are checked when the admin saves. Blank fields are "not set":
the admin's form sends "" for every empty box, and families saw empty
"IFSC" / "UPI ID" rows under an option.
"""
import re
from typing import Optional

TEXT_FIELDS = ("label", "bank_name", "branch", "account_holder",
               "account_number", "ifsc", "upi_id")

# RBI format: 4 letters (bank), a zero, 6 letters or digits (branch).
_IFSC = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")
# name@handle, e.g. school.fees@okhdfcbank
_UPI = re.compile(r"^[A-Za-z0-9._-]{2,256}@[A-Za-z][A-Za-z0-9.-]{1,63}$")


def blank_to_none(v: Optional[str]) -> Optional[str]:
    if v is None:
        return None
    v = v.strip()
    return v or None


def clean_ifsc(v: Optional[str]) -> Optional[str]:
    v = blank_to_none(v)
    if v is None:
        return None
    v = v.upper()
    if not _IFSC.match(v):
        raise ValueError("IFSC should be 11 characters, like HDFC0001234 (4 letters, 0, then 6 letters or digits).")
    return v


def clean_upi(v: Optional[str]) -> Optional[str]:
    v = blank_to_none(v)
    if v is None:
        return None
    if not _UPI.match(v):
        raise ValueError("UPI ID should look like name@bank, e.g. schoolfees@okhdfcbank.")
    return v


def clean_account_number(v: Optional[str]) -> Optional[str]:
    v = blank_to_none(v)
    if v is None:
        return None
    digits = re.sub(r"[\s-]", "", v)
    if not digits.isdigit() or not 6 <= len(digits) <= 18:
        raise ValueError("Account number should be 6–18 digits.")
    return digits


def payable(info) -> bool:
    """True if a family could pay with this option: bank details or UPI/QR."""
    return any(getattr(info, f, None) for f in
               ("account_number", "upi_id", "qr_code_url"))


def bank_pair_problem(fields: dict, old) -> Optional[str]:
    """What's missing when a save leaves an account number without its IFSC
    or the reverse (QA 2026-12-16): a bank transfer needs both. `fields` are
    the values being saved, `old` the stored option (or None)."""
    merged = {k: (fields[k] if k in fields else getattr(old, k, None))
              for k in ("account_number", "ifsc")}
    has_account, has_ifsc = bool(merged["account_number"]), bool(merged["ifsc"])
    if has_account and not has_ifsc:
        return "Add the IFSC code for this bank account."
    if has_ifsc and not has_account:
        return "Add the account number for this IFSC code."
    return None
