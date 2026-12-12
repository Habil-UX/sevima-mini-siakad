from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.jadwal import (
    ConflictItemResponse,
    ConflictsListResponse,
    JadwalPayload,
    JadwalResponse,
)
from app.services.scheduling_service import SchedulingService

router = APIRouter(prefix="/api/schedules", tags=["Jadwal & Ruangan"])


def get_scheduling_service(db: Session = Depends(get_db)) -> SchedulingService:
    return SchedulingService(db)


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
    summary="Perbarui jadwal kuliah (mengecualikan bentrok terhadap dirinya sendiri)",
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
    summary="Hapus jadwal kuliah",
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
    description="Mendeteksi seluruh bentrok jadwal yang ada menggunakan algoritma Grouping + Sort & Sweep O(n log n + k).",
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
