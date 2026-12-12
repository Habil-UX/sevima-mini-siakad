from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.pmb import (
    ApprovalResponse,
    CalonMahasiswaCreate,
    CalonMahasiswaResponse,
    PMBStatsResponse,
    RejectResponse,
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
    description="Mendaftarkan calon mahasiswa baru dengan status awal `pending`. Memvalidasi format email, nomor HP Indonesia, serta referensi `program_studi_id` dan `jalur_masuk`.",
    responses={
        400: {"description": "Format input (email/phone/tanggal lahir) tidak valid"},
        404: {"description": "Program studi atau jalur masuk tidak ditemukan"},
        409: {"description": "Email sudah terdaftar"},
    },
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
    description="Mengembalikan detail status pendaftaran (`pending`, `approved`, `rejected`) beserta NIM jika sudah disetujui.",
    responses={
        404: {"description": "Calon mahasiswa tidak ditemukan"},
    },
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
    description="Mengubah status pendaftar `pending` menjadi `approved` dan menerbitkan NIM unik secara atomik melalui tabel `nim_counter`. Pemanggilan ulang pada pendaftar yang sudah `approved` bersifat idempotent.",
    responses={
        400: {"description": "Data prodi/tahun tidak valid untuk generate NIM"},
        404: {"description": "Calon mahasiswa tidak ditemukan"},
        409: {"description": "Konflik state: pendaftar berstatus rejected tidak dapat disetujui"},
    },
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
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.put(
    "/reject/{id}",
    response_model=RejectResponse,
    status_code=status.HTTP_200_OK,
    summary="Tolak pendaftaran calon mahasiswa",
    description="Mengubah status pendaftar `pending` menjadi `rejected`. Pendaftar yang sudah `approved` tidak dapat ditolak (`409 Conflict`).",
    responses={
        404: {"description": "Calon mahasiswa tidak ditemukan"},
        409: {"description": "Konflik state: pendaftar berstatus approved tidak dapat ditolak"},
    },
)
def reject_registration(
    id: int,
    service: PMBService = Depends(get_pmb_service),
) -> RejectResponse:
    try:
        calon, is_idempotent = service.reject(id)
        message = (
            "Pendaftar sudah berstatus ditolak sebelumnya"
            if is_idempotent
            else "Pendaftaran calon mahasiswa berhasil ditolak"
        )
        return RejectResponse(
            message=message,
            idempotent=is_idempotent,
            data=CalonMahasiswaResponse.model_validate(calon),
        )
    except PendaftarNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvalidStatusTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.get(
    "/stats",
    response_model=PMBStatsResponse,
    status_code=status.HTTP_200_OK,
    summary="Statistik pendaftaran PMB",
    description="Mengembalikan agregasi SQL (`GROUP BY` & `COUNT` dengan `OUTER JOIN`) jumlah pendaftar per status, jalur masuk, dan program studi.",
)
def get_pmb_stats(
    service: PMBService = Depends(get_pmb_service),
) -> PMBStatsResponse:
    return service.get_stats()
