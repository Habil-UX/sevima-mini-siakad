from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.finance import BillingStatus


class GenerateBillingRequest(BaseModel):
    semester: str = Field(..., pattern=r"^\d{5}$", examples=["20252"])
    semester_start: date = Field(..., examples=["2026-02-02"])


class PaymentCreateRequest(BaseModel):
    billing_id: int = Field(..., gt=0)
    amount: Decimal = Field(..., gt=0)
    method_kode: str = Field(default="VA_BCA", examples=["VA_BCA"])
    transaction_id: str | None = None


class WebhookPaymentPayload(BaseModel):
    transaction_id: str = Field(..., min_length=3)
    billing_id: int = Field(..., gt=0)
    amount: Decimal = Field(..., gt=0)
    status: str = Field(..., examples=["settlement"])
    method_kode: str = Field(default="VA_BCA")


class BillingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nim: str
    semester: str
    amount: str
    denda: str
    paid_amount: str
    remaining: str
    due_date: date
    status: BillingStatus


class PaymentResponse(BaseModel):
    id: int
    billing_id: int
    transaction_id: str
    amount: str
    method_kode: str
    billing_status: BillingStatus
    paid_at: datetime
    receipt_sent: bool = True
