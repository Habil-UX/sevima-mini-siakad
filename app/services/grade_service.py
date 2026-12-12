from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.grade_history import GradeHistory
from app.models.jadwal import Dosen, Jadwal
from app.models.krs import KRS, KRSDetail, Matakuliah, SkalaNilai
from app.services.grade_exceptions import (
    AttendanceRequirementError,
    AuditReasonRequiredError,
    GradeError,
    GradeForbiddenError,
    GradeNotFoundError,
)
from app.services.presensi_port import PresensiPort

MIN_ATTENDANCE_PERCENTAGE = 75.0


class GradeService:
    """
    Service layer untuk manajemen nilai dengan 5 langkah ketat:
    1. Otorisasi dosen pengampu (is_pengampu -> 403 sebelum baca data mhs).
    2. Lock baris krs_detail (with_for_update -> 404 jika tidak ditemukan).
    3. Guard presensi >= 75% melalui PresensiPort (DIP).
    4. Idempotensi (jika huruf sama dengan nilai saat ini -> no-op).
    5. Audit trail (alasan wajib saat edit) + update krs_detail.nilai dalam 1 transaksi atomik.
    """

    def __init__(self, db: Session, presensi_port: PresensiPort) -> None:
        self.db = db
        self.presensi_port = presensi_port

    def is_pengampu(self, kelas_id: int, dosen_id: int) -> bool:
        stmt = (
            select(Jadwal.id)
            .where(Jadwal.kelas_id == kelas_id, Jadwal.dosen_id == dosen_id)
            .limit(1)
        )
        return self.db.execute(stmt).scalar_one_or_none() is not None

    def input_nilai(
        self,
        dosen_id: int,
        kelas_id: int,
        nim: str,
        huruf: str,
        reason: str | None = None,
    ) -> tuple[KRSDetail, bool]:
        """Mengembalikan (krs_detail, changed_flag)."""
        # 1. Otorisasi pengampu sebelum mengakses data mahasiswa
        if not self.is_pengampu(kelas_id=kelas_id, dosen_id=dosen_id):
            raise GradeForbiddenError(
                f"Dosen id {dosen_id} bukan pengampu kelas #{kelas_id}"
            )

        # Validasi huruf terhadap skala_nilai di DB
        skala_row = self.db.get(SkalaNilai, huruf)
        if skala_row is None:
            raise GradeError(f"Nilai huruf '{huruf}' tidak terdaftar pada skala_nilai")

        try:
            # 2. Fetch krs_detail dengan FOR UPDATE row lock
            dialect_name = self.db.bind.dialect.name if self.db.bind is not None else "sqlite"
            stmt = (
                select(KRSDetail)
                .join(KRS, KRS.id == KRSDetail.krs_id)
                .where(KRS.nim == nim, KRSDetail.kelas_id == kelas_id)
                .order_by(KRS.semester.desc())
                .limit(1)
            )
            if dialect_name != "sqlite":
                stmt = stmt.with_for_update()

            detail = self.db.execute(stmt).scalar_one_or_none()
            if detail is None:
                raise GradeNotFoundError(
                    f"Data KRS mahasiswa '{nim}' untuk kelas #{kelas_id} tidak ditemukan"
                )

            # 3. Guard presensi < 75% (tepat 75.0% diperbolehkan)
            attendance = self.presensi_port.persentase(nim, kelas_id)
            if attendance < MIN_ATTENDANCE_PERCENTAGE:
                raise AttendanceRequirementError(
                    f"Nilai tidak dapat diinput: presensi mahasiswa {nim} ({attendance:.1f}%) "
                    f"kurang dari batas minimum {MIN_ATTENDANCE_PERCENTAGE:.0f}%"
                )

            # 4. Idempotency check
            if detail.nilai == huruf:
                return detail, False

            # 5. Audit trail (alasan wajib saat mengubah nilai yang sudah ada)
            old_value = detail.nilai
            cleaned_reason = reason.strip() if reason else None
            if old_value is not None and not cleaned_reason:
                raise AuditReasonRequiredError(
                    "Alasan perubahan nilai (reason) wajib diisi saat mengedit nilai yang sudah ada"
                )

            history = GradeHistory(
                grade_id=detail.id,
                nilai_lama=old_value,
                nilai_baru=huruf,
                changed_by=dosen_id,
                reason=cleaned_reason or "Input nilai awal",
            )
            detail.nilai = huruf
            self.db.add(history)
            self.db.commit()
            self.db.refresh(detail)
            return detail, True
        except Exception:
            self.db.rollback()
            raise

    def get_grade_history(self, nim: str) -> list[dict]:
        stmt = (
            select(
                GradeHistory.id,
                GradeHistory.grade_id,
                KRS.nim,
                KRS.semester,
                KRSDetail.kode_mk,
                Matakuliah.nama,
                GradeHistory.nilai_lama,
                GradeHistory.nilai_baru,
                GradeHistory.changed_by,
                Dosen.nama,
                GradeHistory.changed_at,
                GradeHistory.reason,
            )
            .join(KRSDetail, KRSDetail.id == GradeHistory.grade_id)
            .join(KRS, KRS.id == KRSDetail.krs_id)
            .join(Matakuliah, Matakuliah.kode_mk == KRSDetail.kode_mk)
            .join(Dosen, Dosen.id == GradeHistory.changed_by)
            .where(KRS.nim == nim)
            .order_by(GradeHistory.changed_at.desc(), GradeHistory.id.desc())
        )
        rows = self.db.execute(stmt).all()
        return [
            {
                "id": r[0],
                "grade_id": r[1],
                "nim": r[2],
                "semester": r[3],
                "kode_mk": r[4],
                "nama_mk": r[5],
                "nilai_lama": r[6],
                "nilai_baru": r[7],
                "changed_by": r[8],
                "nama_dosen": r[9],
                "changed_at": r[10],
                "reason": r[11],
            }
            for r in rows
        ]
