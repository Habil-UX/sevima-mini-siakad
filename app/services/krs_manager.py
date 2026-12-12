from datetime import datetime, time, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload
from sqlalchemy.orm.exc import StaleDataError

from app.models.krs import (
    KRS,
    KRSAuditLog,
    KRSDetail,
    KRSNotification,
    KRSStatus,
    Matakuliah,
    SkalaNilai,
    prerequisite_table,
)
from app.models.pmb import CalonMahasiswa
from app.services.krs_exceptions import (
    ForbiddenError,
    KRSError,
    KRSLockedError,
    KRSNotFoundError,
    KRSValidationError,
    TransitionError,
)
from app.services.krs_validators import (
    KRSContext,
    ValidationResult,
    Validator,
    build_chain,
    create_default_validators,
)

EDITABLE_STATUSES = {KRSStatus.DRAFT, KRSStatus.REVISION}

DEFAULT_SKALA_NILAI = [
    {"huruf": "A", "bobot": Decimal("4.00"), "lulus": True},
    {"huruf": "A-", "bobot": Decimal("3.70"), "lulus": True},
    {"huruf": "B+", "bobot": Decimal("3.30"), "lulus": True},
    {"huruf": "B", "bobot": Decimal("3.00"), "lulus": True},
    {"huruf": "B-", "bobot": Decimal("2.70"), "lulus": True},
    {"huruf": "C+", "bobot": Decimal("2.30"), "lulus": True},
    {"huruf": "C", "bobot": Decimal("2.00"), "lulus": True},
    {"huruf": "D", "bobot": Decimal("1.00"), "lulus": False},
    {"huruf": "E", "bobot": Decimal("0.00"), "lulus": False},
]

DEFAULT_MATAKULIAH = [
    {"kode_mk": "IF101", "nama": "Kalkulus I", "sks": 3, "hari": 1, "jam_mulai": time(8, 0), "jam_selesai": time(10, 30)},
    {"kode_mk": "IF102", "nama": "Kalkulus II", "sks": 3, "hari": 2, "jam_mulai": time(8, 0), "jam_selesai": time(10, 30)},
    {"kode_mk": "IF103", "nama": "Dasar Pemrograman", "sks": 4, "hari": 1, "jam_mulai": time(13, 0), "jam_selesai": time(16, 0)},
    {"kode_mk": "IF201", "nama": "Struktur Data", "sks": 4, "hari": 3, "jam_mulai": time(9, 0), "jam_selesai": time(11, 0)},
    {"kode_mk": "IF202", "nama": "Basis Data", "sks": 3, "hari": 4, "jam_mulai": time(9, 0), "jam_selesai": time(11, 30)},
    {"kode_mk": "IF203", "nama": "Pemrograman Web", "sks": 3, "hari": 3, "jam_mulai": time(11, 0), "jam_selesai": time(13, 30)},
    {"kode_mk": "IF204", "nama": "Jaringan Komputer", "sks": 3, "hari": 3, "jam_mulai": time(10, 0), "jam_selesai": time(12, 0)},
    {"kode_mk": "IF301", "nama": "Kecerdasan Buatan", "sks": 3, "hari": 5, "jam_mulai": time(8, 0), "jam_selesai": time(10, 30)},
]

DEFAULT_PREREQUISITES = [
    {"kode_mk": "IF102", "kode_prasyarat": "IF101"},
    {"kode_mk": "IF201", "kode_prasyarat": "IF103"},
]


class KRSManager:
    """
    Service layer untuk pengelolaan KRS (SRP, Dependency Injection, State Machine,
    Pessimistic & Optimistic Locking, serta ACID Transaction Management).
    """

    def __init__(
        self, db: Session, validators: list[Validator] | None = None
    ) -> None:
        self.db = db
        self._validators = validators if validators is not None else create_default_validators()
        self._chain = build_chain(self._validators)

    def _ensure_student_exists(self, nim: str) -> None:
        student = self.db.execute(
            select(CalonMahasiswa).where(CalonMahasiswa.nim == nim)
        ).scalar_one_or_none()
        if student is None:
            raise KRSNotFoundError(f"Mahasiswa dengan NIM '{nim}' tidak ditemukan")

    def _get_locked_krs(self, nim: str, semester: str) -> KRS:
        dialect_name = self.db.bind.dialect.name if self.db.bind is not None else "sqlite"
        stmt = (
            select(KRS)
            .options(selectinload(KRS.details).joinedload(KRSDetail.matakuliah))
            .where(KRS.nim == nim, KRS.semester == semester)
        )
        if dialect_name != "sqlite":
            stmt = stmt.with_for_update()

        krs = self.db.execute(stmt).scalar_one_or_none()
        if krs is None:
            raise KRSNotFoundError(
                f"KRS untuk NIM '{nim}' semester '{semester}' tidak ditemukan"
            )
        return krs

    def _get_or_create_locked_krs(self, nim: str, semester: str) -> KRS:
        self._ensure_student_exists(nim)
        dialect_name = self.db.bind.dialect.name if self.db.bind is not None else "sqlite"

        stmt = (
            select(KRS)
            .options(selectinload(KRS.details).joinedload(KRSDetail.matakuliah))
            .where(KRS.nim == nim, KRS.semester == semester)
        )
        if dialect_name != "sqlite":
            stmt = stmt.with_for_update()

        krs = self.db.execute(stmt).scalar_one_or_none()
        if krs is not None:
            return krs

        krs = KRS(nim=nim, semester=semester, status=KRSStatus.DRAFT)
        self.db.add(krs)
        try:
            self.db.flush()
        except IntegrityError:
            self.db.rollback()
            krs = self.db.execute(stmt).scalar_one()
        return krs

    def get_krs(self, nim: str, semester: str) -> KRS:
        stmt = (
            select(KRS)
            .options(selectinload(KRS.details).joinedload(KRSDetail.matakuliah))
            .where(KRS.nim == nim, KRS.semester == semester)
        )
        krs = self.db.execute(stmt).scalar_one_or_none()
        if krs is None:
            raise KRSNotFoundError(
                f"KRS untuk NIM '{nim}' semester '{semester}' tidak ditemukan"
            )
        return krs

    def add_course(self, nim: str, semester: str, kode_mk: str) -> KRS:
        krs = self._get_or_create_locked_krs(nim, semester)

        if krs.status not in EDITABLE_STATUSES:
            raise KRSLockedError(
                f"KRS terkunci: tidak dapat menambah mata kuliah saat status '{krs.status.value}'"
            )

        target_course = self.db.get(Matakuliah, kode_mk)
        if target_course is None:
            raise KRSNotFoundError(f"Mata kuliah '{kode_mk}' tidak ditemukan")

        existing_courses = [detail.matakuliah for detail in krs.details]
        context = KRSContext(
            nim=nim,
            semester=semester,
            existing_courses=existing_courses,
            target_course=target_course,
            session=self.db,
        )

        # Fail-fast validation chain saat add_course
        result = self._chain.validate(context)
        if not result.ok:
            raise KRSValidationError(result.message)

        detail = KRSDetail(krs_id=krs.id, kode_mk=target_course.kode_mk)
        self.db.add(detail)
        # Sentuh parent row agar SQLAlchemy version_id_col (optimistic lock) ikut naik
        krs.updated_at = datetime.now(timezone.utc)
        try:
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise KRSValidationError(
                f"Double enrollment: mata kuliah {kode_mk} sudah ada di KRS"
            ) from exc

        return self.get_krs(nim, semester)

    def remove_course(self, nim: str, semester: str, kode_mk: str) -> KRS:
        krs = self._get_or_create_locked_krs(nim, semester)

        if krs.status not in EDITABLE_STATUSES:
            raise KRSLockedError(
                f"KRS terkunci: tidak dapat menghapus mata kuliah saat status '{krs.status.value}'"
            )

        target_detail = next(
            (d for d in krs.details if d.kode_mk == kode_mk),
            None,
        )
        if target_detail is None:
            raise KRSNotFoundError(
                f"Mata kuliah '{kode_mk}' tidak ditemukan pada KRS semester '{semester}'"
            )

        krs.details.remove(target_detail)
        krs.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        return self.get_krs(nim, semester)

    def validate_krs(self, nim: str, semester: str) -> list[ValidationResult]:
        """
        Validasi menyeluruh (collect-all) seluruh mata kuliah di dalam KRS.
        """
        krs = self.get_krs(nim, semester)
        return self._validate_krs_instance(krs)

    def _validate_krs_instance(self, krs: KRS) -> list[ValidationResult]:
        courses = [detail.matakuliah for detail in krs.details]
        failures: list[ValidationResult] = []
        seen_messages: set[str] = set()

        for idx, course in enumerate(courses):
            other_courses = courses[:idx] + courses[idx + 1 :]
            context = KRSContext(
                nim=krs.nim,
                semester=krs.semester,
                existing_courses=other_courses,
                target_course=course,
                session=self.db,
            )
            for validator in self._validators:
                res = validator.check(context)
                if not res.ok and res.message not in seen_messages:
                    seen_messages.add(res.message)
                    failures.append(res)

        return failures

    def submit_krs(self, nim: str, semester: str) -> KRS:
        """
        Transisi DRAFT/REVISION -> SUBMITTED oleh mahasiswa dalam satu transaksi atomik.
        Urutan: lock -> check_transition (fail fast) -> cek tidak kosong -> full validate -> transition -> commit.
        """
        try:
            krs = self._get_locked_krs(nim, semester)
            prev_status = krs.status

            # 1. Fail-fast cek transisi sebelum validasi berat
            krs.check_transition(KRSStatus.SUBMITTED, "mahasiswa")

            # 2. Tolak KRS kosong
            if not krs.details:
                raise KRSValidationError(
                    "KRS kosong tidak dapat disubmit; tambahkan minimal 1 mata kuliah"
                )

            # 3. Re-validasi penuh seluruh mata kuliah
            failures = self._validate_krs_instance(krs)
            if failures:
                joined = "; ".join(f.message for f in failures)
                raise KRSValidationError(f"Validasi KRS gagal saat submit: {joined}")

            # 4. Mutasi status hanya melalui krs.transition()
            krs.transition(KRSStatus.SUBMITTED, "mahasiswa")
            krs.submitted_at = datetime.now(timezone.utc)

            self.db.add(
                KRSAuditLog(
                    krs_id=krs.id,
                    actor_role="mahasiswa",
                    actor_id=nim,
                    from_status=prev_status.value,
                    to_status=KRSStatus.SUBMITTED.value,
                    catatan="Mahasiswa mengajukan KRS untuk persetujuan Dosen PA",
                )
            )
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        return self.get_krs(nim, semester)

    def approve_krs(
        self,
        nim: str,
        semester: str,
        dosen_pa_id: int,
        expected_version: int | None = None,
    ) -> KRS:
        """
        Transisi SUBMITTED -> APPROVED oleh Dosen PA dalam SATU transaksi ACID:
        1) status -> APPROVED, 2) approved_at, 3) insert KRSAuditLog, 4) insert KRSNotification.
        """
        try:
            krs = self._get_locked_krs(nim, semester)
            prev_status = krs.status

            # Optimistic Locking check (stale UI protection)
            if expected_version is not None and krs.version != expected_version:
                raise KRSLockedError(
                    f"Versi KRS sudah berubah (diharapkan v{expected_version}, "
                    f"saat ini v{krs.version}). Muat ulang data KRS sebelum menyetujui."
                )

            # Layer 2 Authorization: Ownership check Dosen PA
            if krs.dosen_pa_id is not None and krs.dosen_pa_id != dosen_pa_id:
                raise ForbiddenError(
                    f"Dosen PA id {dosen_pa_id} tidak berwenang menyetujui KRS mahasiswa {nim}"
                )

            krs.transition(KRSStatus.APPROVED, "dosen_pa")
            krs.dosen_pa_id = dosen_pa_id
            krs.approved_at = datetime.now(timezone.utc)

            self.db.add(
                KRSAuditLog(
                    krs_id=krs.id,
                    actor_role="dosen_pa",
                    actor_id=str(dosen_pa_id),
                    from_status=prev_status.value,
                    to_status=KRSStatus.APPROVED.value,
                    catatan="KRS disetujui oleh Dosen PA",
                )
            )
            self.db.add(
                KRSNotification(
                    krs_id=krs.id,
                    nim=nim,
                    pesan=f"KRS semester {semester} Anda telah disetujui oleh Dosen PA.",
                )
            )
            self.db.commit()
        except StaleDataError as exc:
            self.db.rollback()
            raise KRSLockedError(
                "Konflik pembaruan bersamaan (stale version). Silakan muat ulang KRS."
            ) from exc
        except Exception:
            self.db.rollback()
            raise

        return self.get_krs(nim, semester)

    def revise_krs(
        self,
        nim: str,
        semester: str,
        dosen_pa_id: int,
        catatan: str,
        expected_version: int | None = None,
    ) -> KRS:
        """
        Transisi SUBMITTED -> REVISION oleh Dosen PA dengan catatan revisi wajib.
        """
        cleaned_notes = catatan.strip()
        if not cleaned_notes:
            raise KRSValidationError("Catatan revisi dari Dosen PA wajib diisi")

        try:
            krs = self._get_locked_krs(nim, semester)
            prev_status = krs.status

            if expected_version is not None and krs.version != expected_version:
                raise KRSLockedError(
                    f"Versi KRS sudah berubah (diharapkan v{expected_version}, "
                    f"saat ini v{krs.version}). Muat ulang data KRS sebelum meminta revisi."
                )

            if krs.dosen_pa_id is not None and krs.dosen_pa_id != dosen_pa_id:
                raise ForbiddenError(
                    f"Dosen PA id {dosen_pa_id} tidak berwenang meminta revisi KRS mahasiswa {nim}"
                )

            krs.transition(KRSStatus.REVISION, "dosen_pa")
            krs.dosen_pa_id = dosen_pa_id
            krs.catatan_revisi = cleaned_notes

            self.db.add(
                KRSAuditLog(
                    krs_id=krs.id,
                    actor_role="dosen_pa",
                    actor_id=str(dosen_pa_id),
                    from_status=prev_status.value,
                    to_status=KRSStatus.REVISION.value,
                    catatan=cleaned_notes,
                )
            )
            self.db.add(
                KRSNotification(
                    krs_id=krs.id,
                    nim=nim,
                    pesan=f"KRS semester {semester} perlu direvisi: {cleaned_notes}",
                )
            )
            self.db.commit()
        except StaleDataError as exc:
            self.db.rollback()
            raise KRSLockedError(
                "Konflik pembaruan bersamaan (stale version). Silakan muat ulang KRS."
            ) from exc
        except Exception:
            self.db.rollback()
            raise

        return self.get_krs(nim, semester)


def seed_default_krs_data(db: Session) -> dict[str, int]:
    seeded_skala = 0
    if db.execute(select(func.count(SkalaNilai.huruf))).scalar_one() == 0:
        for item in DEFAULT_SKALA_NILAI:
            db.add(SkalaNilai(**item))
        seeded_skala = len(DEFAULT_SKALA_NILAI)

    seeded_mk = 0
    if db.execute(select(func.count(Matakuliah.kode_mk))).scalar_one() == 0:
        for item in DEFAULT_MATAKULIAH:
            db.add(Matakuliah(**item))
        db.flush()
        for prereq in DEFAULT_PREREQUISITES:
            db.execute(prerequisite_table.insert().values(**prereq))
        seeded_mk = len(DEFAULT_MATAKULIAH)

    if seeded_skala or seeded_mk:
        db.commit()

    return {"skala_nilai": seeded_skala, "matakuliah": seeded_mk}


__all__ = [
    "KRSManager",
    "KRSError",
    "KRSNotFoundError",
    "KRSValidationError",
    "ForbiddenError",
    "TransitionError",
    "KRSLockedError",
    "seed_default_krs_data",
]
