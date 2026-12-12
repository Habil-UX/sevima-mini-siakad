from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.krs import (
    KRS,
    KRSAuditLog,
    KRSDetail,
    KRSNotification,
    KRSStatus,
)

INVALIDATABLE_STATUSES = (KRSStatus.SUBMITTED, KRSStatus.APPROVED)


def invalidate_affected_krs(db: Session, kelas_id: int, reason: str) -> list[str]:
    """
    Mengembalikan KRS berstatus SUBMITTED/APPROVED yang mengambil `kelas_id`
    ke status REVISION melalui State Machine (aktor 'system').

    PENTING: Fungsi ini TIDAK memanggil db.commit() agar berpartisipasi dalam
    satu transaksi atomik bersama SchedulingService.update_jadwal() / delete_jadwal().
    """
    stmt = (
        select(KRS)
        .join(KRSDetail, KRSDetail.krs_id == KRS.id)
        .where(
            KRSDetail.kelas_id == kelas_id,
            KRS.status.in_(INVALIDATABLE_STATUSES),
        )
        .distinct()
    )
    affected_krs_list = db.execute(stmt).scalars().all()

    affected_nims: list[str] = []
    for krs in affected_krs_list:
        prev_status = krs.status
        krs.transition(KRSStatus.REVISION, "system")
        krs.catatan_revisi = reason

        db.add(
            KRSAuditLog(
                krs_id=krs.id,
                actor_role="system",
                actor_id="scheduling_service",
                from_status=prev_status.value,
                to_status=KRSStatus.REVISION.value,
                catatan=reason,
            )
        )
        db.add(
            KRSNotification(
                krs_id=krs.id,
                nim=krs.nim,
                pesan=f"KRS semester {krs.semester} dikembalikan ke REVISION: {reason}",
            )
        )
        affected_nims.append(krs.nim)

    return affected_nims
