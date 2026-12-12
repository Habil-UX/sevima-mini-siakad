from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.krs import KRS, KRSDetail, KRSStatus
from app.services.attendance_service import (
    AttendanceError,
    AttendanceRateLimitError,
    AttendanceService,
    DatabasePresensiAdapter,
    ScanRateLimiter,
)


def _create_student(client: TestClient, email: str, nama: str) -> str:
    reg = client.post(
        "/api/pmb/register",
        json={
            "nama_lengkap": nama,
            "email": email,
            "phone": "081234567890",
            "tanggal_lahir": "2005-08-17",
            "alamat": "Jl. Ahmad Yani No. 3, Malang",
            "program_studi_id": 1,
            "jalur_masuk_id": 1,
        },
    )
    return client.put(f"/api/pmb/approve/{reg.json()['id']}").json()["data"]["nim"]


def test_qr_generation_scan_enrollment_expiry_excel_and_ai_insights(
    client: TestClient, db_session: Session
) -> None:
    nim_enrolled = _create_student(client, "att.ok@example.com", "Citra Dewi")
    nim_absent = _create_student(client, "att.abs@example.com", "Eko Saputra")
    nim_outsider = _create_student(client, "att.out@example.com", "Fajar Luar")

    # Daftarkan Citra & Eko di kelas_id=1 (jadwal #1 Senin 08:00), Fajar TIDAK terdaftar
    for nim in (nim_enrolled, nim_absent):
        krs = KRS(nim=nim, semester="20252", status=KRSStatus.APPROVED, dosen_pa_id=1)
        db_session.add(krs)
        db_session.flush()
        db_session.add(KRSDetail(krs_id=krs.id, kode_mk="IF101", kelas_id=1))
    db_session.commit()

    # 1. Generate QR PNG via endpoint GET /api/attendance/qr/1
    qr_resp = client.get("/api/attendance/qr/1")
    assert qr_resp.status_code == 200
    assert qr_resp.headers["content-type"] == "image/png"
    assert qr_resp.content.startswith(b"\x89PNG")
    token1 = qr_resp.headers["x-attendance-token"]

    # 2. Mahasiswa tidak terdaftar (outsider) tidak bisa scan QR kelas orang lain -> 403
    outsider_scan = client.post(
        "/api/attendance/scan",
        json={"token": token1, "nim": nim_outsider},
    )
    assert outsider_scan.status_code == 403

    # 3. Citra scan tepat waktu -> 'hadir'
    ok_scan = client.post(
        "/api/attendance/scan",
        json={"token": token1, "nim": nim_enrolled},
    )
    assert ok_scan.status_code == 200
    assert ok_scan.json()["success"] is True
    assert ok_scan.json()["status"] == "hadir"

    # 4. Duplicate scan di sesi sama -> 400
    dup_scan = client.post(
        "/api/attendance/scan",
        json={"token": token1, "nim": nim_enrolled},
    )
    assert dup_scan.status_code == 400

    # 5. Uji terlambat (menit ke-20) & expired (menit ke-35) lewat service dengan now_override
    base_time = datetime(2026, 3, 9, 8, 0, 0, tzinfo=timezone.utc)
    service = AttendanceService(db_session, rate_limiter=ScanRateLimiter(max_requests=20))
    _, token2, _ = service.generate_attendance_qr(schedule_id=1, now_override=base_time)

    # Scan menit ke-20 -> 'terlambat'
    late_res = service.scan_attendance(
        token=token2, nim=nim_enrolled, now_override=base_time + timedelta(minutes=20)
    )
    assert late_res["status"] == "terlambat"

    # Scan menit ke-35 (>30 menit) -> expired error!
    with pytest.raises(AttendanceError, match="kedaluwarsa"):
        service.scan_attendance(
            token=token2, nim=nim_absent, now_override=base_time + timedelta(minutes=35)
        )

    # 6. Verifikasi DatabasePresensiAdapter (PresensiPort nyata): Citra 100%, Eko 0% (<75%)
    adapter = DatabasePresensiAdapter(db_session)
    assert adapter.persentase(nim_enrolled, 1) == 100.0
    assert adapter.persentase(nim_absent, 1) == 0.0

    # 7. Report per student, warnings <75%, Excel .xlsx export & AI Insights
    stu_rep = client.get(f"/api/attendance/report/student/{nim_enrolled}").json()
    assert stu_rep["courses"][0]["persentase"] == 100.0

    warn_rep = client.get("/api/attendance/report/kelas/1/warnings").json()
    assert warn_rep["warnings_count"] == 1
    assert warn_rep["warnings"][0]["nim"] == nim_absent

    xlsx_resp = client.get("/api/attendance/report/kelas/1/export.xlsx")
    assert xlsx_resp.status_code == 200
    assert xlsx_resp.content.startswith(b"PK")  # Valid .xlsx ZIP header

    insights = client.get("/api/attendance/insights").json()
    assert insights["at_risk_count"] >= 1
    assert nim_absent in insights["at_risk_students"]
    assert any("Senin" in item for item in insights["insights"])
    assert len(insights["actions"]) >= 1

    # 8. Rate limiting (5x max / 60s -> ke-6 ditolak 429)
    limiter = ScanRateLimiter(max_requests=2, window_seconds=60)
    limiter.check_and_record("NIM-SPAM")
    limiter.check_and_record("NIM-SPAM")
    with pytest.raises(AttendanceRateLimitError):
        limiter.check_and_record("NIM-SPAM")
