from pathlib import Path

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.jadwal import Jadwal
from app.schemas.jadwal import (
    ConflictItemResponse,
    ConflictsListResponse,
    JadwalPayload,
    JadwalResponse,
)
from app.services.ai_rescheduler import AIReschedulingService, RescheduleSuggestion
from app.services.scheduling_exceptions import ScheduleNotFoundError
from app.services.scheduling_service import SchedulingService
from app.utils.ics_exporter import export_schedules_to_ics

router = APIRouter(prefix="/api/schedules", tags=["Jadwal & Ruangan"])
dashboard_router = APIRouter(tags=["Admin Dashboard"])


def require_admin_akademik(x_role: str | None = Header(default=None)) -> str:
    if x_role != "admin_akademik":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Akses ditolak: hanya Admin Akademik yang diizinkan mengakses Conflict Resolver",
        )
    return x_role


def get_scheduling_service(
    request: Request, db: Session = Depends(get_db)
) -> SchedulingService:
    subject = getattr(request.app.state, "schedule_subject", None)
    return SchedulingService(db, subject=subject)


@router.post(
    "",
    response_model=JadwalResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Buat jadwal kuliah baru",
    responses={
        400: {"description": "Format waktu/hari tidak valid"},
        404: {"description": "Ruangan, dosen, atau kelas tidak ditemukan"},
        409: {"description": "Bentrok ruangan/dosen atau kapasitas ruangan tidak mencukupi"},
    },
)
def create_schedule(
    payload: JadwalPayload,
    service: SchedulingService = Depends(get_scheduling_service),
) -> JadwalResponse:
    jadwal = service.create_jadwal(payload)
    return JadwalResponse.model_validate(jadwal)


@router.put(
    "/{jadwal_id}",
    response_model=JadwalResponse,
    status_code=status.HTTP_200_OK,
    summary="Perbarui jadwal kuliah (invalidate KRS, catat Outbox, lalu notify Observers)",
    responses={
        400: {"description": "Format waktu/hari tidak valid"},
        404: {"description": "Jadwal, ruangan, dosen, atau kelas tidak ditemukan"},
        409: {"description": "Bentrok ruangan/dosen atau kapasitas ruangan tidak mencukupi"},
    },
)
def update_schedule(
    jadwal_id: int,
    payload: JadwalPayload,
    service: SchedulingService = Depends(get_scheduling_service),
) -> JadwalResponse:
    jadwal = service.update_jadwal(jadwal_id, payload)
    return JadwalResponse.model_validate(jadwal)


@router.delete(
    "/{jadwal_id}",
    status_code=status.HTTP_200_OK,
    summary="Hapus jadwal kuliah (invalidate KRS, catat Outbox, lalu notify Observers)",
    responses={404: {"description": "Jadwal tidak ditemukan"}},
)
def delete_schedule(
    jadwal_id: int,
    service: SchedulingService = Depends(get_scheduling_service),
) -> dict[str, str]:
    service.delete_jadwal(jadwal_id)
    return {"message": f"Jadwal id {jadwal_id} berhasil dihapus"}


@router.get(
    "/conflicts",
    response_model=ConflictsListResponse,
    status_code=status.HTTP_200_OK,
    summary="Daftar seluruh bentrok jadwal (room_conflict & lecturer_conflict)",
)
def list_schedule_conflicts(
    service: SchedulingService = Depends(get_scheduling_service),
) -> ConflictsListResponse:
    conflicts = service.get_all_conflicts()
    return ConflictsListResponse(
        total_conflicts=len(conflicts),
        conflicts=[
            ConflictItemResponse(type=c.type, affected=list(c.affected))
            for c in conflicts
        ],
    )


@router.get(
    "/conflicts/{jadwal_id}/suggestions",
    response_model=list[RescheduleSuggestion],
    status_code=status.HTTP_200_OK,
    summary="Saran alternatif jadwal tervalidasi AI (khusus Admin Akademik)",
    responses={
        403: {"description": "Hanya Admin Akademik"},
        404: {"description": "Jadwal tidak ditemukan"},
    },
)
def get_reschedule_suggestions(
    jadwal_id: int,
    _role: str = Depends(require_admin_akademik),
    db: Session = Depends(get_db),
) -> list[RescheduleSuggestion]:
    rescheduler = AIReschedulingService(db)
    return rescheduler.suggest_alternatives(jadwal_id)


@router.post(
    "/conflicts/{jadwal_id}/apply",
    response_model=JadwalResponse,
    status_code=status.HTTP_200_OK,
    summary="Terapkan saran AI melalui prinsip 'Satu Pintu' (SchedulingService.update_jadwal)",
    responses={
        403: {"description": "Hanya Admin Akademik"},
        404: {"description": "Jadwal tidak ditemukan"},
        409: {"description": "Slot sudah terisi / bentrok oleh admin lain"},
    },
)
def apply_reschedule_suggestion(
    jadwal_id: int,
    suggestion: RescheduleSuggestion,
    _role: str = Depends(require_admin_akademik),
    db: Session = Depends(get_db),
    service: SchedulingService = Depends(get_scheduling_service),
) -> JadwalResponse:
    existing = db.get(Jadwal, jadwal_id)
    if existing is None:
        raise ScheduleNotFoundError(f"Jadwal dengan id {jadwal_id} tidak ditemukan")

    # Prinsip Satu Pintu: konstruksi JadwalPayload dan panggil SchedulingService.update_jadwal()
    payload = JadwalPayload(
        kelas_id=existing.kelas_id,
        ruangan_kode=suggestion.ruangan,
        dosen_id=existing.dosen_id,
        hari=suggestion.hari,
        jam_mulai=suggestion.jam_mulai,
        jam_selesai=suggestion.jam_selesai,
    )
    updated = service.update_jadwal(jadwal_id, payload)
    return JadwalResponse.model_validate(updated)


@router.get(
    "/export.ics",
    summary="Ekspor jadwal kuliah ke format iCalendar (.ics)",
)
def export_ics(db: Session = Depends(get_db)) -> Response:
    jadwals = list(db.execute(select(Jadwal).order_by(Jadwal.id.asc())).scalars().all())
    ics_content = export_schedules_to_ics(jadwals)
    return Response(
        content=ics_content,
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="jadwal-sevima.ics"'},
    )


@dashboard_router.get(
    "/admin/conflict-resolver",
    response_class=HTMLResponse,
    summary="Admin Conflict Resolver Dashboard (UI)",
)
def conflict_resolver_ui() -> HTMLResponse:
    template_path = Path(__file__).resolve().parent.parent / "templates" / "conflict_resolver.html"
    return HTMLResponse(content=template_path.read_text(encoding="utf-8"))
