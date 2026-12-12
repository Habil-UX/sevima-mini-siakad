from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.krs import KRS
from app.schemas.krs import (
    CourseActionRequest,
    KRSResponse,
    KRSValidationResponse,
)
from app.services.krs_manager import (
    KRSConflictError,
    KRSManager,
    KRSNotFoundError,
    KRSValidationError,
)

router = APIRouter(prefix="/api/krs", tags=["KRS"])


def get_krs_manager(db: Session = Depends(get_db)) -> KRSManager:
    return KRSManager(db)


def _to_krs_response(krs: KRS) -> KRSResponse:
    total_sks = sum(d.matakuliah.sks for d in krs.details)
    return KRSResponse(
        id=krs.id,
        nim=krs.nim,
        semester=krs.semester,
        status=krs.status,
        dosen_pa_id=krs.dosen_pa_id,
        total_sks=total_sks,
        details=krs.details,
    )


@router.post(
    "/courses",
    response_model=KRSResponse,
    status_code=status.HTTP_200_OK,
    summary="Tambah mata kuliah ke KRS",
    description="Menambahkan mata kuliah ke KRS (`DRAFT`/`REVISION`) setelah lolos seluruh Chain of Responsibility validators (duplikasi, batas 24 SKS, prasyarat nilai >= C, dan jadwal bentrok).",
    responses={
        400: {"description": "Gagal validasi aturan KRS (duplikasi, SKS > 24, prasyarat, atau jadwal bentrok)"},
        404: {"description": "Mahasiswa (NIM) atau mata kuliah tidak ditemukan"},
        409: {"description": "KRS tidak dapat diubah (status SUBMITTED atau APPROVED)"},
    },
)
def add_course_to_krs(
    payload: CourseActionRequest,
    manager: KRSManager = Depends(get_krs_manager),
) -> KRSResponse:
    try:
        krs = manager.add_course(payload.nim, payload.semester, payload.kode_mk)
        return _to_krs_response(krs)
    except KRSNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except KRSConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except KRSValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.delete(
    "/courses",
    response_model=KRSResponse,
    status_code=status.HTTP_200_OK,
    summary="Hapus mata kuliah dari KRS",
    description="Menghapus mata kuliah dari KRS yang masih berstatus `DRAFT` atau `REVISION`.",
    responses={
        404: {"description": "Mahasiswa, KRS, atau mata kuliah di KRS tidak ditemukan"},
        409: {"description": "KRS tidak dapat diubah (status SUBMITTED atau APPROVED)"},
    },
)
def remove_course_from_krs(
    payload: CourseActionRequest,
    manager: KRSManager = Depends(get_krs_manager),
) -> KRSResponse:
    try:
        krs = manager.remove_course(payload.nim, payload.semester, payload.kode_mk)
        return _to_krs_response(krs)
    except KRSNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except KRSConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.get(
    "/{nim}/{semester}",
    response_model=KRSResponse,
    status_code=status.HTTP_200_OK,
    summary="Lihat detail KRS mahasiswa per semester",
    responses={404: {"description": "KRS tidak ditemukan"}},
)
def get_krs_detail(
    nim: str,
    semester: str,
    manager: KRSManager = Depends(get_krs_manager),
) -> KRSResponse:
    try:
        krs = manager.get_krs(nim, semester)
        return _to_krs_response(krs)
    except KRSNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get(
    "/{nim}/{semester}/validate",
    response_model=KRSValidationResponse,
    status_code=status.HTTP_200_OK,
    summary="Validasi menyeluruh (collect-all) seluruh mata kuliah dalam KRS",
    responses={404: {"description": "KRS tidak ditemukan"}},
)
def validate_krs_all(
    nim: str,
    semester: str,
    manager: KRSManager = Depends(get_krs_manager),
) -> KRSValidationResponse:
    try:
        krs = manager.get_krs(nim, semester)
        failures = manager.validate_krs(nim, semester)
        return KRSValidationResponse(
            nim=nim,
            semester=semester,
            valid=len(failures) == 0,
            total_sks=sum(d.matakuliah.sks for d in krs.details),
            errors=[f.message for f in failures],
        )
    except KRSNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
