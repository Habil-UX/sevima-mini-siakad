from datetime import date

from fastapi import APIRouter, Depends, Header, Request, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.finance import Billing
from app.schemas.finance import (
    BillingResponse,
    GenerateBillingRequest,
    PaymentCreateRequest,
    PaymentResponse,
    WebhookPaymentPayload,
)
from app.services.finance_service import FinanceService

router = APIRouter(prefix="/api/finance", tags=["Keuangan (SPP)"])


def get_finance_service(db: Session = Depends(get_db)) -> FinanceService:
    return FinanceService(db)


def _to_billing_resp(b: Billing) -> BillingResponse:
    return BillingResponse(
        id=b.id,
        nim=b.nim,
        semester=b.semester,
        amount=f"{b.amount:.2f}",
        denda=f"{b.denda:.2f}",
        paid_amount=f"{b.paid_amount:.2f}",
        remaining=f"{b.remaining:.2f}",
        due_date=b.due_date,
        status=b.status,
    )


@router.post(
    "/billings/generate",
    response_model=list[BillingResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Generate tagihan SPP awal semester untuk semua mahasiswa aktif",
)
def generate_semester_billings(
    payload: GenerateBillingRequest,
    service: FinanceService = Depends(get_finance_service),
) -> list[BillingResponse]:
    created = service.generate_billing(payload.semester, payload.semester_start)
    return [_to_billing_resp(b) for b in created]


@router.post(
    "/billings/{billing_id}/late-fee",
    response_model=BillingResponse,
    summary="Hitung denda keterlambatan & tandai overdue bila melewati due_date",
)
def apply_late_fee(
    billing_id: int,
    as_of: date | None = None,
    service: FinanceService = Depends(get_finance_service),
) -> BillingResponse:
    billing = service.calculate_late_fee(billing_id, as_of=as_of)
    return _to_billing_resp(billing)


@router.post(
    "/payments",
    response_model=PaymentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Catat pembayaran SPP manual (mendukung partial & paid)",
)
def record_payment(
    payload: PaymentCreateRequest,
    service: FinanceService = Depends(get_finance_service),
) -> PaymentResponse:
    payment, billing = service.process_payment(
        billing_id=payload.billing_id,
        amount=payload.amount,
        method_kode=payload.method_kode,
        transaction_id=payload.transaction_id,
    )
    return PaymentResponse(
        id=payment.id,
        billing_id=billing.id,
        transaction_id=payment.transaction_id,
        amount=f"{payment.amount:.2f}",
        method_kode=payment.method.kode,
        billing_status=billing.status,
        paid_at=payment.paid_at,
        receipt_sent=True,
    )


@router.post(
    "/webhook/payment",
    status_code=status.HTTP_200_OK,
    summary="Webhook simulasi payment gateway (verifikasi HMAC-SHA256)",
)
async def payment_webhook(
    request: Request,
    payload: WebhookPaymentPayload,
    x_webhook_signature: str | None = Header(default=None),
    service: FinanceService = Depends(get_finance_service),
) -> dict:
    raw_body = await request.body()
    payment, billing = service.handle_webhook(
        raw_body=raw_body,
        signature=x_webhook_signature,
        transaction_id=payload.transaction_id,
        billing_id=payload.billing_id,
        amount=payload.amount,
        gateway_status=payload.status,
        method_kode=payload.method_kode,
    )
    return {
        "ok": True,
        "transaction_id": payload.transaction_id,
        "billing_status": billing.status.value if billing else None,
        "processed": payment is not None,
    }


@router.get(
    "/students/{nim}",
    summary="Ringkasan tagihan SPP per mahasiswa (total, sudah bayar, sisa)",
)
def get_student_billing(
    nim: str,
    service: FinanceService = Depends(get_finance_service),
) -> dict:
    return service.get_student_summary(nim)


@router.get(
    "/dashboard",
    summary="Dashboard Keuangan & AI Financial Insights (collection rate, grafik bulanan, top 10 tunggakan)",
)
def get_finance_dashboard(
    service: FinanceService = Depends(get_finance_service),
) -> dict:
    return service.get_dashboard_and_ai_report()
