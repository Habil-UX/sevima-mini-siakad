from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.pmb import (
    ApprovalResponse,
    CalonMahasiswaCreate,
    CalonMahasiswaResponse,
    PMBStatsResponse,
)
from app.services.pmb_service import (
    DuplicateEmailError,
    InvalidStatusTransitionError,
    JalurMasukNotFoundError,
    PMBService,
    PendaftarNotFoundError,
    ProgramStudiNotFoundError,
)

router = APIRouter(prefix="/api/pmb", tags=["PMB"])


def get_pmb_service(db: Session = Depends(get_db)) -> PMBService:
    return PMBService(db)


@router.post(
    "/register",
    response_model=CalonMahasiswaResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Daftar calon mahasiswa baru",
)
def register_calon_mahasiswa(
    payload: CalonMahasiswaCreate,
    service: PMBService = Depends(get_pmb_service),
) -> CalonMahasiswaResponse:
    try:
        calon = service.register(payload)
        return CalonMahasiswaResponse.model_validate(calon)
    except DuplicateEmailError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except (ProgramStudiNotFoundError, JalurMasukNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get(
    "/status/{id}",
    response_model=CalonMahasiswaResponse,
    status_code=status.HTTP_200_OK,
    summary="Cek status pendaftaran & NIM calon mahasiswa",
)
def get_registration_status(
    id: int,
    service: PMBService = Depends(get_pmb_service),
) -> CalonMahasiswaResponse:
    try:
        calon = service.get_status(id)
        return CalonMahasiswaResponse.model_validate(calon)
    except PendaftarNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.put(
    "/approve/{id}",
    response_model=ApprovalResponse,
    status_code=status.HTTP_200_OK,
    summary="Approve pendaftaran dan generate NIM otomatis (idempotent)",
)
def approve_registration(
    id: int,
    service: PMBService = Depends(get_pmb_service),
) -> ApprovalResponse:
    try:
        calon, is_idempotent = service.approve(id)
        message = (
            "Pendaftar sudah disetujui sebelumnya; mengembalikan NIM yang sama"
            if is_idempotent
            else "Pendaftaran disetujui dan NIM berhasil diterbitkan"
        )
        return ApprovalResponse(
            message=message,
            idempotent=is_idempotent,
            data=CalonMahasiswaResponse.model_validate(calon),
        )
    except PendaftarNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvalidStatusTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get(
    "/stats",
    response_model=PMBStatsResponse,
    status_code=status.HTTP_200_OK,
    summary="Statistik pendaftaran PMB",
)
def get_pmb_stats(
    service: PMBService = Depends(get_pmb_service),
) -> PMBStatsResponse:
    return service.get_stats()

