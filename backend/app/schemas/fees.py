"""
Pydantic schemas for Fee structures and payments.
"""

import re
from datetime import datetime, timedelta, timezone
from typing import Annotated, Optional

from pydantic import AfterValidator, BaseModel, field_validator, model_validator

from app.core.school_time import SCHOOL_TZ, MIN_YEAR
from app.schemas.bounds import Money, PositiveMoney, Required, SchoolGrade, Text


def _year_label(v: str) -> str:
    # Fees saved under any other text ("abc") match no school year, so no
    # screen ever shows them (QA 2026-12-18).
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}", v) or (int(v[:4]) + 1) % 100 != int(v[5:]):
        raise ValueError("Enter the school year like 2026-27.")
    return v


class FeeStructureCreate(BaseModel):
    academic_year: Annotated[Required(20), AfterValidator(_year_label)]
    grade: SchoolGrade
    base_amount: Money = 0.0
    economics_fee: Money = 0.0
    computer_fee: Money = 0.0
    ai_fee: Money = 0.0


class FeeStructureUpdate(BaseModel):
    base_amount: Optional[Money] = None
    economics_fee: Optional[Money] = None
    computer_fee: Optional[Money] = None
    ai_fee: Optional[Money] = None


class FeeStructureResponse(BaseModel):
    id: int
    academic_year: str
    grade: int
    base_amount: float
    economics_fee: float
    computer_fee: float
    ai_fee: float
    total_amount: float

    model_config = {"from_attributes": True}


class FeePaymentCreate(BaseModel):
    student_id: int
    amount: PositiveMoney
    notes: Optional[Text(1000)] = None
    paid_at: Optional[datetime] = None  # defaults to now() if not provided

    @field_validator("paid_at")
    @classmethod
    def _not_in_the_future(cls, v: Optional[datetime]) -> Optional[datetime]:
        # A payment dated next month was accepted, putting money that hasn't
        # been received into the ledger. Half a day of slack covers time zones.
        if v is None:
            return v
        # Year 1 overflowed the UTC conversion below into a 500 (pentest
        # 2026-12-12); no real payment is that old.
        if v.year < MIN_YEAR:
            raise ValueError(f"The payment date must be in {MIN_YEAR} or later.")
        # A time without a zone is the admin's wall clock, which is school
        # time. It was read as UTC, so a payment received at 11:30 PM on
        # 10 Dec was stored as 23:30 UTC and shown everywhere as 11 Dec.
        aware = v if v.tzinfo else v.replace(tzinfo=SCHOOL_TZ)
        if aware > datetime.now(timezone.utc) + timedelta(hours=12):
            raise ValueError("The payment date is in the future. Use the date it was received.")
        return aware.astimezone(timezone.utc)


class FeePaymentUpdate(BaseModel):
    amount: PositiveMoney
    notes: Optional[Text(1000)] = None


class FeePaymentResponse(BaseModel):
    id: int
    student_id: int
    amount: float
    paid_at: datetime
    updated_by_admin_id: Optional[int] = None
    notes: Optional[str] = None

    model_config = {"from_attributes": True}


class PaymentInfoCreate(BaseModel):
    label: Optional[Text(100)] = None
    bank_name: Optional[Text(200)] = None
    branch: Optional[Text(200)] = None
    account_holder: Optional[Text(200)] = None
    account_number: Optional[Text(50)] = None
    ifsc: Optional[Text(20)] = None
    upi_id: Optional[Text(100)] = None
    # No qr_code_url: the QR is set only by uploading an image
    # (POST /fees/payment-info/{slot}/qr). Taking a URL here let any address
    # be shown to parents as the school's payment QR.

    @field_validator("label", "bank_name", "branch", "account_holder", mode="after")
    @classmethod
    def _blank_is_unset(cls, v):
        from app.core.payment_details import blank_to_none
        return blank_to_none(v)

    @field_validator("ifsc", mode="after")
    @classmethod
    def _ifsc(cls, v):
        from app.core.payment_details import clean_ifsc
        return clean_ifsc(v)

    @field_validator("upi_id", mode="after")
    @classmethod
    def _upi(cls, v):
        from app.core.payment_details import clean_upi
        return clean_upi(v)

    @field_validator("account_number", mode="after")
    @classmethod
    def _account(cls, v):
        from app.core.payment_details import clean_account_number
        return clean_account_number(v)


class PaymentInfoResponse(BaseModel):
    id: int
    slot: int = 1
    label: Optional[str] = None
    bank_name: Optional[str] = None
    branch: Optional[str] = None
    account_holder: Optional[str] = None
    account_number: Optional[str] = None
    ifsc: Optional[str] = None
    upi_id: Optional[str] = None
    qr_code_url: Optional[str] = None
    updated_at: datetime

    model_config = {"from_attributes": True}

    @field_validator("label", "bank_name", "branch", "account_holder",
                     "account_number", "ifsc", "upi_id")
    @classmethod
    def _blank_is_unset(cls, v):
        # Rows saved before 2026-12-07 hold "" for every box left empty.
        from app.core.payment_details import blank_to_none
        return blank_to_none(v)

    @field_validator("qr_code_url")
    @classmethod
    def _as_media_url(cls, v: Optional[str]) -> Optional[str]:
        # Uploads before 2026-10-16 stored "bucket/key", which the fee screens
        # turned into a MinIO presigned URL on MinIO's own host — not one a
        # phone can reach. Every response gives the media-proxy URL instead.
        if v and not v.startswith("http") and "/" in v:
            from app.services import storage_service
            bucket, key = v.split("/", 1)
            return storage_service.get_public_url(bucket, key)
        return v


class StudentFeeSummary(BaseModel):
    """Aggregated fee info for a specific student shown to parents."""
    student_id: int
    # Whose fees these are, for the note on a UPI payment. From here, not the
    # app's child switcher, so it always belongs to the balance beside it.
    student_name: Optional[str] = None
    academic_year: str
    grade: int
    total_fee: float
    total_paid: float
    balance_due: float
    # False when the school hasn't set this year's fee for the grade. Without
    # it the app showed "Total ₹0, Balance due ₹0" in green — read as nothing
    # owed — when the fee simply wasn't entered yet.
    fee_set: bool = True
    # Fee breakdown
    base_amount: float = 0.0
    economics_fee: float = 0.0
    computer_fee: float = 0.0
    ai_fee: float = 0.0
    payments: list[FeePaymentResponse]
    payment_options: list[PaymentInfoResponse] = []
    # Paid beyond the fee (see fee_math.refund_due); worked out here so every
    # student and parent fee response carries it.
    refund_due: float = 0.0

    @model_validator(mode="after")
    def _work_out_refund(self):
        from app.core.fee_math import refund_due
        self.refund_due = refund_due(self.total_fee, self.total_paid, fee_set=self.fee_set)
        return self
