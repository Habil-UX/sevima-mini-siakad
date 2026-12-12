from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.krs import KRS, Matakuliah
from app.schemas.krs import (
    ApproveKRSRequest,
    CourseActionRequest,
    KRSResponse,
    KRSValidationResponse,
    MatakuliahResponse,
    RecommendKRSRequest,
    RecommendKRSResponse,
    ReviseKRSRequest,
)
from app.services.krs_exceptions import KRSNotFoundError
from app.services.krs_manager import KRSManager
from app.services.krs_recommender import CandidateCourse, recommend_krs_schedule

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
        version=krs.version,
        submitted_at=krs.submitted_at,
        approved_at=krs.approved_at,
        catatan_revisi=krs.catatan_revisi,
        total_sks=total_sks,
        details=krs.details,
    )


@router.post(
    "/courses",
    response_model=KRSResponse,
    status_code=status.HTTP_200_OK,
    summary="Tambah mata kuliah ke KRS",
    responses={
        400: {"description": "Gagal validasi aturan KRS (duplikasi, SKS > 24, prasyarat, atau jadwal bentrok)"},
        404: {"description": "Mahasiswa (NIM) atau mata kuliah tidak ditemukan"},
        409: {"description": "KRS terkunci (status SUBMITTED atau APPROVED)"},
    },
)
def add_course_to_krs(
    payload: CourseActionRequest,
    manager: KRSManager = Depends(get_krs_manager),
) -> KRSResponse:
    krs = manager.add_course(payload.nim, payload.semester, payload.kode_mk)
    return _to_krs_response(krs)


@router.delete(
    "/courses",
    response_model=KRSResponse,
    status_code=status.HTTP_200_OK,
    summary="Hapus mata kuliah dari KRS",
    responses={
        404: {"description": "Mahasiswa, KRS, atau mata kuliah di KRS tidak ditemukan"},
        409: {"description": "KRS terkunci (status SUBMITTED atau APPROVED)"},
    },
)
def remove_course_from_krs(
    payload: CourseActionRequest,
    manager: KRSManager = Depends(get_krs_manager),
) -> KRSResponse:
    krs = manager.remove_course(payload.nim, payload.semester, payload.kode_mk)
    return _to_krs_response(krs)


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
    krs = manager.get_krs(nim, semester)
    return _to_krs_response(krs)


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
    krs = manager.get_krs(nim, semester)
    failures = manager.validate_krs(nim, semester)
    return KRSValidationResponse(
        nim=nim,
        semester=semester,
        valid=len(failures) == 0,
        total_sks=sum(d.matakuliah.sks for d in krs.details),
        errors=[f.message for f in failures],
    )


@router.post(
    "/{nim}/{semester}/submit",
    response_model=KRSResponse,
    status_code=status.HTTP_200_OK,
    summary="Submit KRS oleh Mahasiswa (DRAFT/REVISION -> SUBMITTED)",
    responses={
        400: {"description": "KRS kosong atau gagal validasi menyeluruh"},
        404: {"description": "KRS tidak ditemukan"},
        409: {"description": "Transisi status tidak diizinkan"},
    },
)
def submit_krs_endpoint(
    nim: str,
    semester: str,
    manager: KRSManager = Depends(get_krs_manager),
) -> KRSResponse:
    krs = manager.submit_krs(nim, semester)
    return _to_krs_response(krs)


@router.post(
    "/{nim}/{semester}/approve",
    response_model=KRSResponse,
    status_code=status.HTTP_200_OK,
    summary="Approve KRS oleh Dosen PA (SUBMITTED -> APPROVED, ACID Transaction)",
    responses={
        403: {"description": "Dosen PA bukan pembimbing akademik mahasiswa terkait"},
        404: {"description": "KRS tidak ditemukan"},
        409: {"description": "Transisi tidak diizinkan atau stale version conflict"},
    },
)
def approve_krs_endpoint(
    nim: str,
    semester: str,
    payload: ApproveKRSRequest,
    manager: KRSManager = Depends(get_krs_manager),
) -> KRSResponse:
    krs = manager.approve_krs(
        nim=nim,
        semester=semester,
        dosen_pa_id=payload.dosen_pa_id,
        expected_version=payload.version,
    )
    return _to_krs_response(krs)


@router.post(
    "/{nim}/{semester}/revise",
    response_model=KRSResponse,
    status_code=status.HTTP_200_OK,
    summary="Minta revisi KRS oleh Dosen PA (SUBMITTED -> REVISION)",
    responses={
        400: {"description": "Catatan revisi kosong / tidak valid"},
        403: {"description": "Dosen PA bukan pembimbing akademik mahasiswa terkait"},
        404: {"description": "KRS tidak ditemukan"},
        409: {"description": "Transisi tidak diizinkan atau stale version conflict"},
    },
)
def revise_krs_endpoint(
    nim: str,
    semester: str,
    payload: ReviseKRSRequest,
    manager: KRSManager = Depends(get_krs_manager),
) -> KRSResponse:
    krs = manager.revise_krs(
        nim=nim,
        semester=semester,
        dosen_pa_id=payload.dosen_pa_id,
        catatan=payload.catatan,
        expected_version=payload.version,
    )
    return _to_krs_response(krs)


@router.post(
    "/recommend",
    response_model=RecommendKRSResponse,
    status_code=status.HTTP_200_OK,
    summary="Bonus (+10%): Rekomendasi jadwal KRS optimal berbasis CSP Backtracking",
    responses={404: {"description": "Salah satu kode mata kuliah tidak ditemukan"}},
)
def recommend_krs_endpoint(
    payload: RecommendKRSRequest,
    db: Session = Depends(get_db),
) -> RecommendKRSResponse:
    candidates: list[CandidateCourse] = []
    for item in payload.courses:
        mk = db.get(Matakuliah, item.kode_mk)
        if mk is None:
            raise KRSNotFoundError(f"Mata kuliah '{item.kode_mk}' tidak ditemukan")
        candidates.append(CandidateCourse(matakuliah=mk, is_wajib=item.is_wajib))

    rec = recommend_krs_schedule(candidates, max_sks=payload.max_sks)
    return RecommendKRSResponse(
        recommended_courses=[MatakuliahResponse.model_validate(mk) for mk in rec.selected],
        total_sks=rec.total_sks,
        mandatory_count=rec.mandatory_count,
        skipped_kode_mk=rec.skipped_kode_mk,
    )
