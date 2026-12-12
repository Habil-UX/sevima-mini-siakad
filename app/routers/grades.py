from pathlib import Path

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.grade import (
    GradeHistoryItemResponse,
    IPKResponse,
    IPSResponse,
    NilaiIn,
    NilaiUpdateResponse,
    TranscriptResponse,
)
from app.services.gpa_calculator import GPACalculator, NilaiRepo, determine_predikat
from app.services.grade_service import GradeService
from app.services.presensi_port import DictPresensiStub, PresensiPort
from app.utils.pdf_generator import generate_transcript_pdf, render_transcript_html

router = APIRouter(prefix="/api/grades", tags=["Nilai & Transkrip"])
dosen_form_router = APIRouter(tags=["Form Web Dosen"])


def get_current_dosen(x_dosen_id: int | None = Header(default=None)) -> int:
    """Identitas dosen diambil dari header autentikasi (BUKAN dari request body)."""
    if x_dosen_id is None or x_dosen_id <= 0:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Header autentikasi X-Dosen-Id wajib disertakan",
        )
    return x_dosen_id


def get_presensi_port(request: Request) -> PresensiPort:
    port = getattr(request.app.state, "presensi_port", None)
    if port is None:
        port = DictPresensiStub()
        request.app.state.presensi_port = port
    return port


def get_grade_service(
    db: Session = Depends(get_db),
    presensi_port: PresensiPort = Depends(get_presensi_port),
) -> GradeService:
    return GradeService(db, presensi_port=presensi_port)


def get_gpa_calculator(db: Session = Depends(get_db)) -> GPACalculator:
    return GPACalculator(NilaiRepo(db))


@router.put(
    "/kelas/{kelas_id}/nilai/{nim}",
    response_model=NilaiUpdateResponse,
    status_code=status.HTTP_200_OK,
    summary="Input / edit nilai mahasiswa (idempotent + audit trail)",
    responses={
        400: {"description": "Presensi < 75%, alasan edit kosong, atau format huruf salah"},
        401: {"description": "Header X-Dosen-Id tidak disertakan"},
        403: {"description": "Dosen bukan pengampu kelas terkait"},
        404: {"description": "Data KRS mahasiswa untuk kelas terkait tidak ditemukan"},
    },
)
def put_student_grade(
    kelas_id: int,
    nim: str,
    payload: NilaiIn,
    dosen_id: int = Depends(get_current_dosen),
    grade_service: GradeService = Depends(get_grade_service),
    gpa_calc: GPACalculator = Depends(get_gpa_calculator),
) -> NilaiUpdateResponse:
    detail, changed = grade_service.input_nilai(
        dosen_id=dosen_id,
        kelas_id=kelas_id,
        nim=nim,
        huruf=payload.huruf,
        reason=payload.reason,
    )
    ipk = gpa_calc.calculate_ipk(nim)
    return NilaiUpdateResponse(
        grade_id=detail.id,
        nim=nim,
        kelas_id=kelas_id,
        kode_mk=detail.kode_mk,
        nilai=detail.nilai or payload.huruf,
        changed=changed,
        ipk=f"{ipk:.2f}",
    )


@router.get(
    "/ips/{nim}/{semester}",
    response_model=IPSResponse,
    status_code=status.HTTP_200_OK,
    summary="Hitung IPS mahasiswa per semester (string Decimal ROUND_HALF_UP)",
)
def get_ips(
    nim: str,
    semester: str,
    gpa_calc: GPACalculator = Depends(get_gpa_calculator),
) -> IPSResponse:
    ips = gpa_calc.calculate_ips(nim, semester)
    return IPSResponse(nim=nim, semester=semester, ips=f"{ips:.2f}")


@router.get(
    "/ipk/{nim}",
    response_model=IPKResponse,
    status_code=status.HTTP_200_OK,
    summary="Hitung IPK kumulatif & predikat kelulusan (compute-on-read)",
)
def get_ipk(
    nim: str,
    gpa_calc: GPACalculator = Depends(get_gpa_calculator),
) -> IPKResponse:
    ipk = gpa_calc.calculate_ipk(nim)
    return IPKResponse(nim=nim, ipk=f"{ipk:.2f}", predikat=determine_predikat(ipk))


@router.get(
    "/history/{nim}",
    response_model=list[GradeHistoryItemResponse],
    status_code=status.HTTP_200_OK,
    summary="Lihat riwayat perubahan nilai (audit trail) per mahasiswa",
)
def get_grade_history(
    nim: str,
    grade_service: GradeService = Depends(get_grade_service),
) -> list[GradeHistoryItemResponse]:
    rows = grade_service.get_grade_history(nim)
    return [GradeHistoryItemResponse(**r) for r in rows]


@router.get(
    "/transcript/{nim}",
    response_model=TranscriptResponse,
    status_code=status.HTTP_200_OK,
    summary="Ambil full academic record / transkrip JSON mahasiswa",
)
def get_transcript_json(
    nim: str,
    gpa_calc: GPACalculator = Depends(get_gpa_calculator),
) -> TranscriptResponse:
    data = gpa_calc.get_transcript(nim)
    return TranscriptResponse(**data)


@router.get(
    "/transcript/{nim}/html",
    response_class=HTMLResponse,
    summary="Pratinjau HTML resmi Transkrip Akademik",
)
def get_transcript_html(
    nim: str,
    gpa_calc: GPACalculator = Depends(get_gpa_calculator),
) -> HTMLResponse:
    data = gpa_calc.get_transcript(nim)
    return HTMLResponse(content=render_transcript_html(data))


@router.get(
    "/transcript/{nim}/pdf",
    summary="Download Transkrip Akademik resmi dalam format PDF (ReportLab)",
)
def get_transcript_pdf(
    nim: str,
    gpa_calc: GPACalculator = Depends(get_gpa_calculator),
) -> Response:
    data = gpa_calc.get_transcript(nim)
    pdf_bytes = generate_transcript_pdf(data)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="transkrip-{nim}.pdf"'},
    )


@dosen_form_router.get(
    "/dosen/input-nilai",
    response_class=HTMLResponse,
    summary="Form web sederhana untuk input & edit nilai dosen",
)
def lecturer_input_nilai_form() -> HTMLResponse:
    template_path = Path(__file__).resolve().parent.parent / "templates" / "input_nilai.html"
    return HTMLResponse(content=template_path.read_text(encoding="utf-8"))
