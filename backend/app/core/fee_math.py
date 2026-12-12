"""Fee arithmetic shared by the fee summary and the payment guard.

The over-balance check in record_fee_payment must compute a student's total
fee exactly the way the fee summary does, or an admin would be refused a
payment the balance on screen says is still due (J-11). Keeping the one
formula here, as a pure function, stops the two from drifting apart.
"""

from decimal import Decimal
from typing import Iterable, Optional

# Optional subjects that carry their own line-item fee, mapped to the
# FeeStructure column holding that fee.
_OPTIONAL_SUBJECT_FEES = {
    "economics": "economics_fee",
    "computer": "computer_fee",
    "ai": "ai_fee",
}


def total_fee_for(
    *,
    base_amount: float,
    economics_fee: float,
    computer_fee: float,
    ai_fee: float,
    additional_subjects: Optional[Iterable[str]],
) -> float:
    """The student's total fee: the grade's base plus each optional subject
    they take. Mirrors app/routers/admin.py get_all_fee_summaries."""
    fees = {
        "economics_fee": economics_fee,
        "computer_fee": computer_fee,
        "ai_fee": ai_fee,
    }
    total = float(base_amount)
    for subj in (additional_subjects or []):
        col = _OPTIONAL_SUBJECT_FEES.get(subj)
        if col is not None:
            total += float(fees[col])
    return total


def balance_due(total_fee: float, total_paid: float) -> float:
    """Outstanding balance, never negative (overpayment shows as ₹0 due)."""
    return max(0.0, round(total_fee - total_paid, 2))


def refund_due(total_fee: float, total_paid: float, *, fee_set: bool = True) -> float:
    """What was paid beyond the fee, never negative. Removing an optional
    subject or moving a student to a cheaper grade after they paid in full left
    the surplus shown nowhere; by the user's choice it shows as "refund due".
    With no fee set there is nothing to measure against, so no refund."""
    if not fee_set:
        return 0.0
    return max(0.0, round(total_paid - total_fee, 2))


def would_overpay(
    total_fee: float, total_paid: float, new_amount, *, tolerance: float = 0.005
) -> bool:
    """True when adding new_amount would push total paid past the total fee.

    Only meaningful when a fee structure exists (total_fee > 0); with no
    structure the total is 0 and there is no balance to exceed, so this
    returns False and the payment is allowed. `tolerance` absorbs float/paise
    rounding so paying the exact balance is never rejected; half a paisa, so
    one more paisa on a paid fee is refused (it was 0.01, QA 2026-12-13).
    """
    if total_fee <= 0:
        return False
    new_amount = float(Decimal(str(new_amount)))
    return (total_paid + new_amount) > (total_fee + tolerance)


def overpaid_under(
    fee: dict, students: Iterable[tuple[str, Optional[Iterable[str]], float]],
    *, tolerance: float = 0.005,
) -> list[tuple[str, float, float]]:
    """Students who have already paid more than `fee` would charge them.

    `fee` holds the four FeeStructure amounts; each student is (username,
    additional_subjects, total paid). Returns (username, new total, paid).
    Lowering a grade's fee used to be accepted below what a student had paid,
    leaving "₹15,000 paid of ₹10,000" with the ₹5,000 surplus shown nowhere —
    the slip the payment guard (J-11) exists to catch.
    """
    out = []
    for name, subjects, paid in students:
        total = total_fee_for(additional_subjects=subjects, **fee)
        if paid > total + tolerance:
            out.append((name, total, paid))
    return out


def unset_fee_grades(summaries: list[dict]) -> list[tuple]:
    """(grade, number of students) for grades whose fee isn't set."""
    counts: dict[int, int] = {}
    for s in summaries:
        if s.get("fee_set") is False:
            counts[s["grade"]] = counts.get(s["grade"], 0) + 1
    return sorted(counts.items())


def fees_to_carry(structures: Iterable, new_label: str) -> list:
    """The fee structures a new academic year starts with.

    Close Year promises the fee structure is kept, but fees are stored per
    year, so the new year began with none: students saw "fee not set" and the
    admin's Fees list was empty while setup still showed fees as done. Each
    grade carries its most recently set fee (year labels sort by start year);
    a grade the new year already has is left alone.
    """
    latest: dict = {}
    taken = set()
    for fs in structures:
        if fs.academic_year == new_label:
            taken.add(fs.grade)
            continue
        have = latest.get(fs.grade)
        if have is None or fs.academic_year > have.academic_year:
            latest[fs.grade] = fs
    return [fs for g, fs in sorted(latest.items()) if g not in taken]
