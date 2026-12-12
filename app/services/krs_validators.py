from abc import ABC, abstractmethod
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models.krs import Matakuliah

MAX_SKS = 24
MIN_PASSING_BOBOT = 2.0


@dataclass(frozen=True)
class ValidationResult:
    ok: bool
    message: str = ""


@dataclass
class KRSContext:
    nim: str
    semester: str
    existing_courses: list[Matakuliah]
    target_course: Matakuliah
    session: Session


def get_unmet_prerequisites(
    nim: str, semester: str, kode_mk: str, db: Session
) -> list[tuple[str, str]]:
    """
    Mengembalikan daftar prasyarat (kode_mk, nama) dari mata kuliah `kode_mk`
    yang belum lulus (bobot < 2.0 / di bawah C) pada semester sebelumnya
    (`k.semester < :semester`).

    Menggunakan tabel `skala_nilai` agar perbandingan bobot bersifat numerik
    (menghindari jebakan perbandingan string leksikografis seperti 'B' < 'C').
    """
    sql = text(
        """
        SELECT mk.kode_mk, mk.nama
        FROM prerequisite p
        JOIN matakuliah mk ON mk.kode_mk = p.kode_prasyarat
        WHERE p.kode_mk = :kode_mk
          AND NOT EXISTS (
            SELECT 1
            FROM krs k
            JOIN krs_detail d ON d.krs_id = k.id
            JOIN skala_nilai s ON s.huruf = d.nilai
            WHERE k.nim = :nim
              AND k.semester < :semester
              AND d.kode_mk = p.kode_prasyarat
              AND s.bobot >= :min_bobot
          )
        ORDER BY mk.kode_mk
        """
    )
    rows = db.execute(
        sql,
        {
            "kode_mk": kode_mk,
            "nim": nim,
            "semester": semester,
            "min_bobot": MIN_PASSING_BOBOT,
        },
    ).all()
    return [(row[0], row[1]) for row in rows]


class Validator(ABC):
    def __init__(self) -> None:
        self._next: Validator | None = None

    def set_next(self, validator: "Validator") -> "Validator":
        self._next = validator
        return validator

    def validate(self, context: KRSContext) -> ValidationResult:
        result = self.check(context)
        if not result.ok or self._next is None:
            return result
        return self._next.validate(context)

    @abstractmethod
    def check(self, context: KRSContext) -> ValidationResult:
        raise NotImplementedError


def build_chain(validators: list[Validator]) -> Validator:
    if not validators:
        raise ValueError("Daftar validator tidak boleh kosong")
    for current, nxt in zip(validators, validators[1:]):
        current.set_next(nxt)
    return validators[0]


class DuplicateValidator(Validator):
    def check(self, context: KRSContext) -> ValidationResult:
        target = context.target_course
        for existing in context.existing_courses:
            if existing.kode_mk == target.kode_mk:
                return ValidationResult(
                    ok=False,
                    message=f"Double enrollment: mata kuliah {target.kode_mk} ({target.nama}) sudah ada di KRS",
                )
        return ValidationResult(ok=True)


class SKSValidator(Validator):
    def __init__(self, max_sks: int = MAX_SKS) -> None:
        super().__init__()
        self.max_sks = max_sks

    def check(self, context: KRSContext) -> ValidationResult:
        current_sks = sum(mk.sks for mk in context.existing_courses)
        total_sks = current_sks + context.target_course.sks
        if total_sks > self.max_sks:
            return ValidationResult(
                ok=False,
                message=f"Total SKS {total_sks} melebihi batas maksimal {self.max_sks} SKS",
            )
        return ValidationResult(ok=True)


class PrerequisiteValidator(Validator):
    def check(self, context: KRSContext) -> ValidationResult:
        unmet = get_unmet_prerequisites(
            nim=context.nim,
            semester=context.semester,
            kode_mk=context.target_course.kode_mk,
            db=context.session,
        )
        if unmet:
            names = ", ".join(nama for _, nama in unmet)
            return ValidationResult(
                ok=False,
                message=f"Prasyarat tidak terpenuhi: {names}",
            )
        return ValidationResult(ok=True)


class ConflictValidator(Validator):
    @staticmethod
    def _is_overlapping(a: Matakuliah, b: Matakuliah) -> bool:
        """
        Rumus interval intersection:
        Bentrok jika hari sama DAN a.jam_mulai < b.jam_selesai DAN b.jam_mulai < a.jam_selesai.
        Menggunakan strict `<` sehingga kelas back-to-back (mis. selesai 11:00, mulai 11:00)
        TIDAK dianggap bentrok.
        """
        return (
            a.hari == b.hari
            and a.jam_mulai < b.jam_selesai
            and b.jam_mulai < a.jam_selesai
        )

    def check(self, context: KRSContext) -> ValidationResult:
        target = context.target_course
        for existing in context.existing_courses:
            if self._is_overlapping(existing, target):
                return ValidationResult(
                    ok=False,
                    message=(
                        f"Jadwal bentrok antara {target.kode_mk} ({target.nama}) "
                        f"dengan {existing.kode_mk} ({existing.nama}) pada hari ke-{target.hari}"
                    ),
                )
        return ValidationResult(ok=True)


class ArrearsValidator(Validator):
    """Memblokir pengisian KRS jika mahasiswa memiliki tunggakan SPP berstatus overdue."""

    def check(self, context: KRSContext) -> ValidationResult:
        if context.session is None:
            return ValidationResult(ok=True)
        from app.services.finance_service import FinanceService

        if FinanceService(context.session).has_unpaid_arrears(context.nim):
            return ValidationResult(
                ok=False,
                message=(
                    f"KRS diblokir: mahasiswa {context.nim} masih memiliki "
                    "tunggakan SPP berstatus overdue. Harap lunasi terlebih dahulu."
                ),
            )
        return ValidationResult(ok=True)


def create_default_validators() -> list[Validator]:
    """
    Urutan default validator (didokumentasikan di ADR-003 & ADR-008):
    1. ArrearsValidator (blokir KRS bila ada tunggakan SPP overdue)
    2. DuplicateValidator (termurah, tanpa query tambahan)
    3. SKSValidator (kalkulasi memori O(n))
    4. PrerequisiteValidator (query SQL NOT EXISTS)
    5. ConflictValidator (cek interval jadwal)
    """
    return [
        ArrearsValidator(),
        DuplicateValidator(),
        SKSValidator(max_sks=MAX_SKS),
        PrerequisiteValidator(),
        ConflictValidator(),
    ]
