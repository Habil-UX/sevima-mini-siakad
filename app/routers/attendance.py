from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.services.attendance_service import AttendanceService

router = APIRouter(prefix="/api/attendance", tags=["Presensi (QR Code)"])


class ScanQRRequest(BaseModel):
    token: str = Field(..., min_length=10)
    nim: str = Field(..., min_length=5, max_length=12)


def get_attendance_service(db: Session = Depends(get_db)) -> AttendanceService:
    return AttendanceService(db)


@router.get(
    "/qr/{schedule_id}",
    summary="Generate QR Code presensi (PNG + JWT HS256 di header X-Attendance-Token)",
)
def generate_qr_endpoint(
    schedule_id: int,
    valid_minutes: int = 15,
    service: AttendanceService = Depends(get_attendance_service),
) -> Response:
    png_bytes, token, _session = service.generate_attendance_qr(
        schedule_id=schedule_id, valid_minutes=valid_minutes
    )
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={"X-Attendance-Token": token},
    )


@router.post(
    "/scan",
    status_code=status.HTTP_200_OK,
    summary="Scan QR presensi mahasiswa (validasi JWT, enrollment, duplikat, rate limit, hadir/terlambat)",
)
def scan_qr_endpoint(
    payload: ScanQRRequest,
    service: AttendanceService = Depends(get_attendance_service),
) -> dict:
    return service.scan_attendance(token=payload.token, nim=payload.nim)


@router.get(
    "/report/student/{nim}",
    summary="Laporan persentase kehadiran per mahasiswa per mata kuliah",
)
def student_attendance_report(
    nim: str,
    service: AttendanceService = Depends(get_attendance_service),
) -> dict:
    return service.get_student_report(nim)


@router.get(
    "/report/kelas/{kelas_id}/warnings",
    summary="Daftar mahasiswa dengan presensi <75% (warning) pada kelas tertentu",
)
def course_attendance_warnings(
    kelas_id: int,
    service: AttendanceService = Depends(get_attendance_service),
) -> dict:
    return service.get_course_warnings(kelas_id)


@router.get(
    "/report/kelas/{kelas_id}/export.xlsx",
    summary="Ekspor laporan presensi kelas ke Excel (.xlsx) untuk dosen",
)
def export_attendance_excel(
    kelas_id: int,
    service: AttendanceService = Depends(get_attendance_service),
) -> Response:
    xlsx_bytes = service.export_course_excel(kelas_id)
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="presensi-kelas-{kelas_id}.xlsx"'},
    )


@router.get(
    "/insights",
    summary="AI Attendance Analyzer: deteksi pola absen & early warning mahasiswa berisiko",
)
def attendance_insights(
    service: AttendanceService = Depends(get_attendance_service),
) -> dict:
    return service.analyze_attendance_insights()
