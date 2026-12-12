import logging
from datetime import date

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy import select

from app.database import SessionLocal
from app.models.finance import Billing, BillingStatus
from app.services.finance_service import FinanceService

logger = logging.getLogger("sevima.scheduler")


def run_overdue_reminder_job() -> int:
    """Cron job harian: hitung denda tagihan lewat jatuh tempo & kirim reminder."""
    db = SessionLocal()
    try:
        service = FinanceService(db)
        today = date.today()
        overdue_candidates = (
            db.execute(
                select(Billing).where(
                    Billing.status.in_([BillingStatus.unpaid, BillingStatus.partial]),
                    Billing.due_date < today,
                )
            )
            .scalars()
            .all()
        )
        for b in overdue_candidates:
            service.calculate_late_fee(b.id, as_of=today)
            logger.info("[REMINDER SPP] Mahasiswa %s memiliki tunggakan overdue (id=%s)", b.nim, b.id)
        return len(overdue_candidates)
    finally:
        db.close()


def create_finance_scheduler() -> BackgroundScheduler:
    """Mengonfigurasi APScheduler untuk tagihan semester & reminder tunggakan."""
    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(
        run_overdue_reminder_job,
        trigger="cron",
        hour=1,
        minute=0,
        id="daily_spp_overdue_reminder",
        replace_existing=True,
    )
    return scheduler
