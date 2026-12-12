from datetime import time

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.models.krs import (
    KRS,
    KRSDetail,
    KRSStatus,
    Matakuliah,
    SkalaNilai,
    prerequisite_table,
)
from app.models.pmb import CalonMahasiswa
from app.services.krs_validators import (
    KRSContext,
    ValidationResult,
    Validator,
    build_chain,
    create_default_validators,
)

EDITABLE_STATUSES = {KRSStatus.DRAFT, KRSStatus.REVISION}

DEFAULT_SKALA_NILAI = [
    {"huruf": "A", "bobot": 4.0},
    {"huruf": "A-", "bobot": 3.7},
    {"huruf": "B+", "bobot": 3.3},
    {"huruf": "B", "bobot": 3.0},
    {"huruf": "B-", "bobot": 2.7},
    {"huruf": "C+", "bobot": 2.3},
    {"huruf": "C", "bobot": 2.0},
    {"huruf": "D", "bobot": 1.0},
    {"huruf": "E", "bobot": 0.0},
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
    {"kode_mk": "IF102", "kode_prasyarat": "IF101"},  # Kalkulus II -> Kalkulus I
    {"kode_mk": "IF201", "kode_prasyarat": "IF103"},  # Struktur Data -> Dasar Pemrograman
]


class KRSError(Exception):
    pass


class KRSNotFoundError(KRSError):
    pass


class KRSConflictError(KRSError):
    pass


class KRSValidationError(KRSError):
    pass


class KRSManager:
    """
    Service layer untuk pengelolaan KRS (SRP & Dependency Injection).
    Tidak mengetahui detail HTTP; menerima daftar Validator melalui constructor.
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
            raise KRSConflictError(
                f"Tidak dapat menambah mata kuliah saat status KRS adalah '{krs.status.value}'"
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
            raise KRSConflictError(
                f"Tidak dapat menghapus mata kuliah saat status KRS adalah '{krs.status.value}'"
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
        self.db.commit()
        return self.get_krs(nim, semester)

    def validate_krs(self, nim: str, semester: str) -> list[ValidationResult]:
        """
        Validasi menyeluruh (collect-all) seluruh mata kuliah di dalam KRS.
        Mengembalikan daftar ValidationResult untuk setiap pelanggaran yang ditemukan.
        """
        krs = self.get_krs(nim, semester)
        courses = [detail.matakuliah for detail in krs.details]
        failures: list[ValidationResult] = []
        seen_messages: set[str] = set()

        for idx, course in enumerate(courses):
            other_courses = courses[:idx] + courses[idx + 1 :]
            context = KRSContext(
                nim=nim,
                semester=semester,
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
