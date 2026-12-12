import os
import time as monotonic_time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from io import BytesIO

import jwt
import openpyxl
import qrcode
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.attendance import AttendanceRecord, AttendanceSession, AttendanceStatus
from app.models.jadwal import Jadwal, Kelas
from app.models.krs import KRS, KRSDetail

JWT_SECRET_KEY = os.getenv("ATTENDANCE_JWT_SECRET", "sevima-mini-qr-jwt-secret-2026-32bytes")
JWT_ALGORITHM = "HS256"
HARI_NAMES = {1: "Senin", 2: "Selasa", 3: "Rabu", 4: "Kamis", 5: "Jumat", 6: "Sabtu"}


class AttendanceError(Exception):
    status_code: int = 400

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code


class AttendanceNotFoundError(AttendanceError):
    status_code: int = 404


class AttendanceForbiddenError(AttendanceError):
    status_code: int = 403


class AttendanceRateLimitError(AttendanceError):
    status_code: int = 429


class ScanRateLimiter:
    """Sliding-window rate limiter per NIM untuk mencegah spam scan QR."""

    def __init__(self, max_requests: int = 5, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check_and_record(self, key: str) -> None:
        now = monotonic_time.monotonic()
        bucket = self._hits[key]
        while bucket and now - bucket[0] > self.window_seconds:
            bucket.popleft()
        if len(bucket) >= self.max_requests:
            raise AttendanceRateLimitError(
                f"Terlalu banyak percobaan scan ({self.max_requests}x/{self.window_seconds}s). "
                "Tunggu sebentar sebelum mencoba lagi."
            )
        bucket.append(now)

    def reset(self) -> None:
        self._hits.clear()


DEFAULT_RATE_LIMITER = ScanRateLimiter(max_requests=5, window_seconds=60)


class DatabasePresensiAdapter:
    """
    Implementasi nyata PresensiPort (Minggu 9) yang membaca data dari modul Presensi QR (Minggu 12).
    """

    def __init__(self, db: Session) -> None:
        self.db = db

    def persentase(self, nim: str, kelas_id: int) -> float:
        total_sessions = self.db.execute(
            select(func.count(AttendanceSession.id))
            .join(Jadwal, Jadwal.id == AttendanceSession.schedule_id)
            .where(Jadwal.kelas_id == kelas_id)
        ).scalar_one()
        if total_sessions == 0:
            return 100.0
        attended = self.db.execute(
            select(func.count(AttendanceRecord.id)).where(
                AttendanceRecord.nim == nim,
                AttendanceRecord.kelas_id == kelas_id,
                AttendanceRecord.status.in_([AttendanceStatus.hadir, AttendanceStatus.terlambat]),
            )
        ).scalar_one()
        return round((attended / total_sessions) * 100.0, 2)


class AttendanceService:
    def __init__(
        self,
        db: Session,
        rate_limiter: ScanRateLimiter | None = None,
    ) -> None:
        self.db = db
        self.rate_limiter = rate_limiter or DEFAULT_RATE_LIMITER

    def generate_attendance_qr(
        self,
        schedule_id: int,
        valid_minutes: int = 15,
        late_window_minutes: int = 30,
        now_override: datetime | None = None,
    ) -> tuple[bytes, str, AttendanceSession]:
        jadwal = self.db.get(Jadwal, schedule_id)
        if jadwal is None:
            raise AttendanceNotFoundError(f"Jadwal dengan id {schedule_id} tidak ditemukan")

        now = now_override or datetime.now(timezone.utc)
        on_time_until = now + timedelta(minutes=valid_minutes)
        expires_at = now + timedelta(minutes=late_window_minutes)
        jti = str(uuid.uuid4())

        session_row = AttendanceSession(
            schedule_id=schedule_id,
            session_token_jti=jti,
            created_at=now,
            expires_at=expires_at,
        )
        self.db.add(session_row)
        self.db.commit()
        self.db.refresh(session_row)

        payload = {
            "schedule_id": schedule_id,
            "jti": jti,
            "iat": int(now.timestamp()),
            "on_time_until": int(on_time_until.timestamp()),
            "exp": int(expires_at.timestamp()),
        }
        token = jwt.encode(payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)

        img = qrcode.make(token)
        buf = BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue(), token, session_row

    def scan_attendance(
        self,
        token: str,
        nim: str,
        now_override: datetime | None = None,
    ) -> dict:
        # 1. Rate limiting (cegah spam scan)
        self.rate_limiter.check_and_record(nim)

        now = now_override or datetime.now(timezone.utc)

        # 2. Decode & validasi JWT (termasuk expiration)
        try:
            payload = jwt.decode(
                token,
                JWT_SECRET_KEY,
                algorithms=[JWT_ALGORITHM],
                options={"verify_exp": now_override is None},
            )
        except jwt.ExpiredSignatureError as exc:
            raise AttendanceError("QR Code presensi sudah kedaluwarsa (expired)") from exc
        except jwt.InvalidTokenError as exc:
            raise AttendanceError("Token QR Code presensi tidak valid") from exc

        exp_ts = payload.get("exp", 0)
        if int(now.timestamp()) > exp_ts:
            raise AttendanceError("QR Code presensi sudah kedaluwarsa (melewati batas 30 menit)")

        schedule_id = payload.get("schedule_id")
        jti = payload.get("jti")
        session_row = self.db.execute(
            select(AttendanceSession).where(AttendanceSession.session_token_jti == jti)
        ).scalar_one_or_none()
        if session_row is None:
            raise AttendanceError("Sesi QR tidak dikenali atau sudah tidak aktif (anti-replay)")

        jadwal = self.db.get(Jadwal, schedule_id)
        if jadwal is None:
            raise AttendanceNotFoundError(f"Jadwal #{schedule_id} tidak ditemukan")

        # 3. Cek enrollment: mahasiswa harus terdaftar di kelas ini (cegah scan kelas orang lain)
        enrolled = self.db.execute(
            select(KRSDetail.id)
            .join(KRS, KRS.id == KRSDetail.krs_id)
            .where(KRS.nim == nim, KRSDetail.kelas_id == jadwal.kelas_id)
            .limit(1)
        ).scalar_one_or_none()
        if enrolled is None:
            raise AttendanceForbiddenError(
                f"Mahasiswa {nim} tidak terdaftar pada kelas #{jadwal.kelas_id}; "
                "tidak dapat scan QR kelas orang lain"
            )

        # 4. Cek duplicate scan pada sesi yang sama
        dup = self.db.execute(
            select(AttendanceRecord.id).where(
                AttendanceRecord.session_id == session_row.id,
                AttendanceRecord.nim == nim,
            )
        ).scalar_one_or_none()
        if dup is not None:
            raise AttendanceError(f"Mahasiswa {nim} sudah melakukan presensi pada sesi ini")

        # 5. Hitung status: hadir (<= 15 menit pertama) vs terlambat (15-30 menit)
        on_time_until = payload.get("on_time_until", exp_ts)
        att_status = (
            AttendanceStatus.hadir
            if int(now.timestamp()) <= on_time_until
            else AttendanceStatus.terlambat
        )

        record = AttendanceRecord(
            session_id=session_row.id,
            schedule_id=jadwal.id,
            kelas_id=jadwal.kelas_id,
            nim=nim,
            status=att_status,
            scanned_at=now,
        )
        self.db.add(record)
        self.db.commit()
        self.db.refresh(record)

        return {
            "success": True,
            "status": att_status.value,
            "schedule_id": jadwal.id,
            "kelas_id": jadwal.kelas_id,
            "nim": nim,
            "scanned_at": record.scanned_at.isoformat(),
            "message": f"Presensi berhasil dicatat dengan status '{att_status.value}'",
        }

    def get_student_report(self, nim: str) -> dict:
        enrolled_kelas = (
            self.db.execute(
                select(KRSDetail.kelas_id)
                .join(KRS, KRS.id == KRSDetail.krs_id)
                .where(KRS.nim == nim, KRSDetail.kelas_id.is_not(None))
                .distinct()
            )
            .scalars()
            .all()
        )
        adapter = DatabasePresensiAdapter(self.db)
        items = []
        for kelas_id in enrolled_kelas:
            kelas = self.db.get(Kelas, kelas_id)
            pct = adapter.persentase(nim, kelas_id)
            items.append(
                {
                    "kelas_id": kelas_id,
                    "nama_kelas": kelas.nama_kelas if kelas else f"Kelas #{kelas_id}",
                    "persentase": pct,
                    "warning": pct < 75.0,
                }
            )
        return {"nim": nim, "courses": items}

    def get_course_warnings(self, kelas_id: int) -> dict:
        kelas = self.db.get(Kelas, kelas_id)
        if kelas is None:
            raise AttendanceNotFoundError(f"Kelas #{kelas_id} tidak ditemukan")

        nims = (
            self.db.execute(
                select(KRS.nim)
                .join(KRSDetail, KRSDetail.krs_id == KRS.id)
                .where(KRSDetail.kelas_id == kelas_id)
                .distinct()
            )
            .scalars()
            .all()
        )
        adapter = DatabasePresensiAdapter(self.db)
        all_students = []
        warnings = []
        for nim in nims:
            pct = adapter.persentase(nim, kelas_id)
            entry = {"nim": nim, "persentase": pct, "warning": pct < 75.0}
            all_students.append(entry)
            if pct < 75.0:
                warnings.append(entry)

        return {
            "kelas_id": kelas_id,
            "nama_kelas": kelas.nama_kelas,
            "total_students": len(all_students),
            "warnings_count": len(warnings),
            "warnings": warnings,
            "students": all_students,
        }

    def export_course_excel(self, kelas_id: int) -> bytes:
        report = self.get_course_warnings(kelas_id)
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = f"Presensi Kelas {kelas_id}"
        ws.append(["NIM", "Persentase Kehadiran (%)", "Status Kelayakan"])
        for row in report["students"]:
            ws.append(
                [
                    row["nim"],
                    row["persentase"],
                    "WARNING (<75%)" if row["warning"] else "MEMENUHI (>=75%)",
                ]
            )
        buf = BytesIO()
        wb.save(buf)
        return buf.getvalue()

    def analyze_attendance_insights(self) -> dict:
        """AI Attendance Analyzer: deteksi pola ketidakhadiran & early warning terstruktur."""
        sessions = self.db.execute(select(AttendanceSession)).scalars().all()
        records = self.db.execute(select(AttendanceRecord)).scalars().all()

        # Mapping (session_id, nim) -> hadir/terlambat
        attended_pairs = {
            (r.session_id, r.nim)
            for r in records
            if r.status in (AttendanceStatus.hadir, AttendanceStatus.terlambat)
        }

        student_absences_by_day: dict[tuple[str, int], int] = defaultdict(int)
        schedule_absence_stats: dict[int, list[int]] = defaultdict(lambda: [0, 0])  # [absent, total]
        at_risk_students: set[str] = set()

        # Evaluasi setiap sesi terhadap mahasiswa yang terdaftar pada kelasnya
        for sess in sessions:
            jadwal = self.db.get(Jadwal, sess.schedule_id)
            if jadwal is None:
                continue
            enrolled_nims = (
                self.db.execute(
                    select(KRS.nim)
                    .join(KRSDetail, KRSDetail.krs_id == KRS.id)
                    .where(KRSDetail.kelas_id == jadwal.kelas_id)
                    .distinct()
                )
                .scalars()
                .all()
            )
            for nim in enrolled_nims:
                schedule_absence_stats[jadwal.id][1] += 1
                if (sess.id, nim) not in attended_pairs:
                    schedule_absence_stats[jadwal.id][0] += 1
                    student_absences_by_day[(nim, jadwal.hari)] += 1

        # Hitung mahasiswa berisiko (<75%) lintas semua kelas
        adapter = DatabasePresensiAdapter(self.db)
        all_enrolled = self.db.execute(
            select(KRS.nim, KRSDetail.kelas_id)
            .join(KRSDetail, KRSDetail.krs_id == KRS.id)
            .where(KRSDetail.kelas_id.is_not(None))
            .distinct()
        ).all()
        for nim, kelas_id in all_enrolled:
            if adapter.persentase(nim, kelas_id) < 75.0:
                at_risk_students.add(nim)

        insights: list[str] = []
        actions: list[str] = []

        if at_risk_students:
            insights.append(
                f"{len(at_risk_students)} mahasiswa berisiko tidak memenuhi syarat presensi (<75%)"
            )
            actions.append(
                f"Kirim early warning & jadwalkan konseling untuk: {', '.join(sorted(at_risk_students))}"
            )

        for (nim, hari), abs_count in sorted(student_absences_by_day.items()):
            if abs_count >= 2:
                hari_label = HARI_NAMES.get(hari, f"Hari-{hari}")
                insights.append(f"Mahasiswa {nim} sering absen pada hari {hari_label} ({abs_count}x)")
                actions.append(f"Hubungi {nim} untuk konseling terkait kehadiran hari {hari_label}")

        for jadwal_id, (abs_cnt, tot_cnt) in schedule_absence_stats.items():
            if tot_cnt > 0 and (abs_cnt / tot_cnt) >= 0.40:
                jadwal = self.db.get(Jadwal, jadwal_id)
                rate = round((abs_cnt / tot_cnt) * 100, 1)
                if jadwal:
                    insights.append(
                        f"Jadwal #{jadwal_id} ({HARI_NAMES.get(jadwal.hari)} {jadwal.jam_mulai.strftime('%H:%M')}) "
                        f"memiliki tingkat absen tinggi ({rate}%)"
                    )
                    actions.append(
                        f"Pertimbangkan reschedule jadwal #{jadwal_id} ke jam yang lebih kondusif"
                    )

        if not insights:
            insights.append("Pola kehadiran mahasiswa saat ini sehat dan di atas ambang 75%.")

        return {
            "at_risk_count": len(at_risk_students),
            "at_risk_students": sorted(at_risk_students),
            "insights": insights,
            "actions": actions,
        }
