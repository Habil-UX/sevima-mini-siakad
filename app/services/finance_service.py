import hashlib
import hmac
import logging
import os
import uuid
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models.finance import Billing, BillingStatus, Payment, PaymentMethod
from app.models.pmb import CalonMahasiswa, ProgramStudi

logger = logging.getLogger("sevima.finance")

WEBHOOK_SECRET = os.getenv("PAYMENT_WEBHOOK_SECRET", "sevima-mini-webhook-secret-2026")
LATE_FEE_PER_WEEK = Decimal("50000.00")

DEFAULT_PAYMENT_METHODS = [
    {"kode": "VA_BCA", "nama": "Virtual Account BCA"},
    {"kode": "VA_BNI", "nama": "Virtual Account BNI"},
    {"kode": "QRIS", "nama": "QRIS Nasional"},
    {"kode": "MANUAL", "nama": "Transfer Manual / Teller"},
]


class FinanceError(Exception):
    status_code: int = 400

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code


class FinanceNotFoundError(FinanceError):
    status_code: int = 404


class WebhookSignatureError(FinanceError):
    status_code: int = 401


def compute_webhook_signature(raw_body: bytes, secret: str = WEBHOOK_SECRET) -> str:
    return hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()


def verify_webhook_signature(
    raw_body: bytes, signature: str | None, secret: str = WEBHOOK_SECRET
) -> bool:
    if not signature:
        return False
    expected = compute_webhook_signature(raw_body, secret)
    return hmac.compare_digest(expected, signature.strip().lower())


def _tariff_for_prodi(prodi: ProgramStudi | None) -> Decimal:
    if prodi is None:
        return Decimal("4500000.00")
    text_check = f"{prodi.nama} {prodi.fakultas}".lower()
    if "teknik" in text_check or "komputer" in text_check or "informatika" in text_check:
        return Decimal("5000000.00")
    if "ekonomi" in text_check or "bisnis" in text_check:
        return Decimal("4000000.00")
    return Decimal("4500000.00")


class FinanceService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def generate_billing(self, semester: str, semester_start: date) -> list[Billing]:
        """Generate tagihan SPP awal semester untuk semua mahasiswa aktif (idempotent)."""
        students = (
            self.db.execute(
                select(CalonMahasiswa)
                .options(joinedload(CalonMahasiswa.program_studi))
                .where(CalonMahasiswa.nim.is_not(None))
            )
            .scalars()
            .all()
        )
        due_date = semester_start + timedelta(days=14)
        created: list[Billing] = []
        for student in students:
            assert student.nim is not None
            exists = self.db.execute(
                select(Billing).where(
                    Billing.nim == student.nim, Billing.semester == semester
                )
            ).scalar_one_or_none()
            if exists is not None:
                continue
            billing = Billing(
                nim=student.nim,
                semester=semester,
                amount=_tariff_for_prodi(student.program_studi),
                denda=Decimal("0.00"),
                paid_amount=Decimal("0.00"),
                due_date=due_date,
                status=BillingStatus.unpaid,
            )
            self.db.add(billing)
            created.append(billing)
        if created:
            self.db.commit()
            for b in created:
                self.db.refresh(b)
        return created

    def calculate_late_fee(self, billing_id: int, as_of: date | None = None) -> Billing:
        billing = self.db.get(Billing, billing_id)
        if billing is None:
            raise FinanceNotFoundError(f"Tagihan id {billing_id} tidak ditemukan")

        today = as_of or date.today()
        if billing.status == BillingStatus.paid or today <= billing.due_date:
            return billing

        days_late = (today - billing.due_date).days
        weeks_late = (days_late + 6) // 7
        billing.denda = (LATE_FEE_PER_WEEK * Decimal(weeks_late)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        billing.status = BillingStatus.overdue
        self.db.commit()
        self.db.refresh(billing)
        return billing

    def process_payment(
        self,
        billing_id: int,
        amount: Decimal,
        method_kode: str,
        transaction_id: str | None = None,
    ) -> tuple[Payment, Billing]:
        """Memproses pembayaran dalam satu transaksi atomik (idempotent via transaction_id)."""
        tx_id = transaction_id or f"TX-{uuid.uuid4().hex[:12].upper()}"
        existing_tx = self.db.execute(
            select(Payment).where(Payment.transaction_id == tx_id)
        ).scalar_one_or_none()
        if existing_tx is not None:
            return existing_tx, existing_tx.billing

        try:
            billing = self.db.get(Billing, billing_id)
            if billing is None:
                raise FinanceNotFoundError(f"Tagihan id {billing_id} tidak ditemukan")

            method = self.db.execute(
                select(PaymentMethod).where(PaymentMethod.kode == method_kode)
            ).scalar_one_or_none()
            if method is None:
                raise FinanceNotFoundError(f"Metode pembayaran '{method_kode}' tidak ditemukan")

            pay_amount = Decimal(str(amount)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            if pay_amount <= Decimal("0.00"):
                raise FinanceError("Nominal pembayaran harus lebih dari 0")

            new_paid = (Decimal(str(billing.paid_amount)) + pay_amount).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            billing.paid_amount = new_paid
            if new_paid >= billing.total_due:
                billing.status = BillingStatus.paid
            else:
                billing.status = BillingStatus.partial

            payment = Payment(
                billing_id=billing.id,
                payment_method_id=method.id,
                transaction_id=tx_id,
                amount=pay_amount,
                status="success",
            )
            self.db.add(payment)
            self.db.commit()
            self.db.refresh(payment)
            self.db.refresh(billing)

            # Simulasi pengiriman kuitansi email setelah commit
            logger.info(
                "[RECEIPT EMAIL] to=%s tx=%s amount=Rp%s status=%s",
                billing.nim,
                tx_id,
                pay_amount,
                billing.status.value,
            )
            return payment, billing
        except Exception:
            self.db.rollback()
            raise

    def handle_webhook(
        self,
        raw_body: bytes,
        signature: str | None,
        transaction_id: str,
        billing_id: int,
        amount: Decimal,
        gateway_status: str,
        method_kode: str = "VA_BCA",
    ) -> tuple[Payment | None, Billing | None]:
        if not verify_webhook_signature(raw_body, signature):
            raise WebhookSignatureError("Signature webhook HMAC-SHA256 tidak valid")

        if gateway_status.lower() not in {"settlement", "capture", "paid", "success"}:
            return None, self.db.get(Billing, billing_id)

        return self.process_payment(
            billing_id=billing_id,
            amount=amount,
            method_kode=method_kode,
            transaction_id=transaction_id,
        )

    def has_unpaid_arrears(self, nim: str) -> bool:
        stmt = (
            select(func.count(Billing.id))
            .where(
                Billing.nim == nim,
                Billing.status == BillingStatus.overdue,
            )
        )
        return self.db.execute(stmt).scalar_one() > 0

    def get_student_summary(self, nim: str) -> dict:
        billings = (
            self.db.execute(select(Billing).where(Billing.nim == nim).order_by(Billing.semester.asc()))
            .scalars()
            .all()
        )
        total = sum((b.total_due for b in billings), Decimal("0.00"))
        paid = sum((Decimal(str(b.paid_amount)) for b in billings), Decimal("0.00"))
        remaining = sum((b.remaining for b in billings), Decimal("0.00"))
        return {
            "nim": nim,
            "total_tagihan": f"{total:.2f}",
            "sudah_bayar": f"{paid:.2f}",
            "sisa": f"{remaining:.2f}",
            "has_overdue_arrears": any(b.status == BillingStatus.overdue for b in billings),
            "billings": [
                {
                    "id": b.id,
                    "semester": b.semester,
                    "amount": f"{Decimal(str(b.amount)):.2f}",
                    "denda": f"{Decimal(str(b.denda)):.2f}",
                    "paid_amount": f"{Decimal(str(b.paid_amount)):.2f}",
                    "remaining": f"{b.remaining:.2f}",
                    "due_date": b.due_date.isoformat(),
                    "status": b.status.value,
                }
                for b in billings
            ],
        }

    def get_dashboard_and_ai_report(self) -> dict:
        billings = self.db.execute(select(Billing)).scalars().all()
        payments = self.db.execute(select(Payment)).scalars().all()

        total_billed = sum((b.total_due for b in billings), Decimal("0.00"))
        total_collected = sum((Decimal(str(b.paid_amount)) for b in billings), Decimal("0.00"))
        paid_count = sum(1 for b in billings if b.status == BillingStatus.paid)
        collection_rate = (
            round((paid_count / len(billings)) * 100, 2) if billings else 0.0
        )

        # Collection rate per program studi
        prodi_stats: dict[str, dict[str, int]] = defaultdict(lambda: {"total": 0, "paid": 0})
        for b in billings:
            student = self.db.execute(
                select(CalonMahasiswa)
                .options(joinedload(CalonMahasiswa.program_studi))
                .where(CalonMahasiswa.nim == b.nim)
            ).scalar_one_or_none()
            prodi_name = (
                student.program_studi.nama
                if student and student.program_studi
                else "Lainnya"
            )
            prodi_stats[prodi_name]["total"] += 1
            if b.status == BillingStatus.paid:
                prodi_stats[prodi_name]["paid"] += 1

        by_prodi = {
            name: round((vals["paid"] / vals["total"]) * 100, 2) if vals["total"] else 0.0
            for name, vals in prodi_stats.items()
        }

        # Grafik pembayaran per bulan
        monthly: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
        for p in payments:
            month_key = p.paid_at.strftime("%Y-%m")
            monthly[month_key] += Decimal(str(p.amount))
        monthly_chart = [
            {"month": m, "total": f"{val:.2f}"} for m, val in sorted(monthly.items())
        ]

        # Top 10 tunggakan terbesar
        arrears_sorted = sorted(
            [b for b in billings if b.remaining > Decimal("0.00")],
            key=lambda b: b.remaining,
            reverse=True,
        )[:10]
        top_10 = [
            {
                "nim": b.nim,
                "semester": b.semester,
                "remaining": f"{b.remaining:.2f}",
                "status": b.status.value,
            }
            for b in arrears_sorted
        ]

        overdue_count = sum(1 for b in billings if b.status == BillingStatus.overdue)
        recommendations = []
        if overdue_count > 0:
            recommendations.append(
                f"Kirim reminder otomatis ke {overdue_count} mahasiswa dengan status tunggakan overdue"
            )
        if collection_rate < 80.0 and billings:
            recommendations.append(
                f"Collection rate saat ini {collection_rate}% (<80%); aktifkan notifikasi berkala menjelang batas KRS"
            )
        if not recommendations:
            recommendations.append("Seluruh tagihan SPP terkendali dengan baik.")

        return {
            "summary": {
                "total_revenue": f"{total_collected:.2f}",
                "total_billed": f"{total_billed:.2f}",
                "collection_rate_pct": collection_rate,
                "total_billings": len(billings),
                "overdue_count": overdue_count,
            },
            "collection_rate_by_prodi": by_prodi,
            "monthly_payments": monthly_chart,
            "top_10_arrears": top_10,
            "ai_recommendations": recommendations,
        }


def seed_default_payment_methods(db: Session) -> int:
    if db.execute(select(func.count(PaymentMethod.id))).scalar_one() > 0:
        return 0
    for item in DEFAULT_PAYMENT_METHODS:
        db.add(PaymentMethod(**item))
    db.commit()
    return len(DEFAULT_PAYMENT_METHODS)
