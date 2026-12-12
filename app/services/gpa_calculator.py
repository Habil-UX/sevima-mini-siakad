from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.krs import KRS, KRSDetail, Matakuliah, SkalaNilai
from app.models.pmb import CalonMahasiswa
from app.services.grade_exceptions import GradeNotFoundError

TWO_PLACES = Decimal("0.01")
ZERO = Decimal("0.00")


@dataclass(frozen=True)
class Skala:
    bobot: Decimal
    lulus: bool


@dataclass(frozen=True)
class NilaiRecord:
    kode_mk: str
    nama_mk: str
    semester: str
    sks: int
    huruf: str


def rata(items: list[tuple[int, Decimal]]) -> Decimal:
    """
    Pure function: menghitung rata-rata tertimbang Σ(sks * bobot) / Σ(sks).
    Pembulatan dilakukan HANYA SEKALI di akhir menggunakan ROUND_HALF_UP.
    Jika total SKS == 0, mengembalikan Decimal("0.00") tanpa ZeroDivisionError.
    """
    total_sks = sum(sks for sks, _ in items)
    if total_sks == 0:
        return ZERO
    total_mutu = sum((Decimal(sks) * bobot for sks, bobot in items), Decimal("0"))
    return (total_mutu / Decimal(total_sks)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def hitung_ips(
    records: list[NilaiRecord], semester: str, skala: dict[str, Skala]
) -> Decimal:
    """
    Pure function: IPS dihitung dari SEMUA mata kuliah pada semester terkait
    (termasuk nilai E / tidak lulus).
    """
    items = [
        (r.sks, skala[r.huruf].bobot)
        for r in records
        if r.semester == semester and r.huruf in skala
    ]
    return rata(items)


def hitung_ipk(
    records: list[NilaiRecord], skala: dict[str, Skala]
) -> Decimal:
    """
    Pure function: IPK dikelompokkan per kode_mk:
    1. Jika MK diulang, ambil nilai TERTINGGI berdasarkan bobot numerik (BUKAN max() string!).
    2. Filter hanya MK yang lulus (skala[huruf].lulus == True).
    3. Hitung Σ(sks * bobot) / Σ(sks) sekali di akhir dengan ROUND_HALF_UP.
    """
    terbaik: dict[str, NilaiRecord] = {}
    for rec in records:
        if rec.huruf not in skala:
            continue
        prev = terbaik.get(rec.kode_mk)
        if prev is None or skala[rec.huruf].bobot > skala[prev.huruf].bobot:
            terbaik[rec.kode_mk] = rec

    passing_items = [
        (rec.sks, skala[rec.huruf].bobot)
        for rec in terbaik.values()
        if skala[rec.huruf].lulus
    ]
    return rata(passing_items)


def determine_predikat(ipk: Decimal) -> str:
    if ipk >= Decimal("3.50"):
        return "Cum Laude (Dengan Pujian)"
    if ipk >= Decimal("3.00"):
        return "Sangat Memuaskan"
    if ipk >= Decimal("2.75"):
        return "Memuaskan"
    if ipk >= Decimal("2.00"):
        return "Cukup"
    return "Belum Memenuhi Syarat Kelulusan"


class NilaiRepo:
    """Thin repository untuk membaca data nilai & skala dari database."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def skala(self) -> dict[str, Skala]:
        rows = self.db.execute(select(SkalaNilai)).scalars().all()
        return {
            row.huruf: Skala(bobot=Decimal(str(row.bobot)), lulus=bool(row.lulus))
            for row in rows
        }

    def records(self, nim: str) -> list[NilaiRecord]:
        stmt = (
            select(
                KRSDetail.kode_mk,
                Matakuliah.nama,
                KRS.semester,
                Matakuliah.sks,
                KRSDetail.nilai,
            )
            .join(KRS, KRS.id == KRSDetail.krs_id)
            .join(Matakuliah, Matakuliah.kode_mk == KRSDetail.kode_mk)
            .where(KRS.nim == nim, KRSDetail.nilai.is_not(None))
            .order_by(KRS.semester.asc(), KRSDetail.kode_mk.asc())
        )
        rows = self.db.execute(stmt).all()
        return [
            NilaiRecord(
                kode_mk=row[0],
                nama_mk=row[1],
                semester=row[2],
                sks=int(row[3]),
                huruf=row[4],
            )
            for row in rows
        ]

    def get_student(self, nim: str) -> CalonMahasiswa:
        stmt = (
            select(CalonMahasiswa)
            .options(joinedload(CalonMahasiswa.program_studi))
            .where(CalonMahasiswa.nim == nim)
        )
        student = self.db.execute(stmt).scalar_one_or_none()
        if student is None:
            raise GradeNotFoundError(f"Mahasiswa dengan NIM '{nim}' tidak ditemukan")
        return student


class GPACalculator:
    """Compute-on-read GPA Calculator (ADR-007) — selalu akurat tanpa stale cache."""

    def __init__(self, repo: NilaiRepo) -> None:
        self.repo = repo

    def calculate_ips(self, nim: str, semester: str) -> Decimal:
        self.repo.get_student(nim)
        return hitung_ips(self.repo.records(nim), semester, self.repo.skala())

    def calculate_ipk(self, nim: str) -> Decimal:
        self.repo.get_student(nim)
        return hitung_ipk(self.repo.records(nim), self.repo.skala())

    def get_transcript(self, nim: str) -> dict:
        student = self.repo.get_student(nim)
        skala = self.repo.skala()
        records = self.repo.records(nim)

        by_semester: dict[str, list[NilaiRecord]] = defaultdict(list)
        for rec in records:
            by_semester[rec.semester].append(rec)

        semesters_out: list[dict] = []
        for sem in sorted(by_semester.keys()):
            sem_recs = by_semester[sem]
            sem_ips = hitung_ips(records, sem, skala)
            rows_out = []
            for r in sem_recs:
                bobot = skala[r.huruf].bobot
                mutu = (Decimal(r.sks) * bobot).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
                rows_out.append(
                    {
                        "kode_mk": r.kode_mk,
                        "nama_mk": r.nama_mk,
                        "sks": r.sks,
                        "nilai": r.huruf,
                        "bobot": f"{bobot:.2f}",
                        "mutu": f"{mutu:.2f}",
                        "lulus": skala[r.huruf].lulus,
                    }
                )
            semesters_out.append(
                {
                    "semester": sem,
                    "ips": f"{sem_ips:.2f}",
                    "total_sks_semester": sum(r.sks for r in sem_recs),
                    "courses": rows_out,
                }
            )

        # Total SKS lulus dihitung dari nilai terbaik per MK (diulang hanya dihitung sekali)
        terbaik: dict[str, NilaiRecord] = {}
        for rec in records:
            if rec.huruf not in skala:
                continue
            prev = terbaik.get(rec.kode_mk)
            if prev is None or skala[rec.huruf].bobot > skala[prev.huruf].bobot:
                terbaik[rec.kode_mk] = rec
        total_sks_lulus = sum(
            r.sks for r in terbaik.values() if skala[r.huruf].lulus
        )

        ipk = hitung_ipk(records, skala)
        angkatan = int(nim[:4]) if len(nim) >= 4 and nim[:4].isdigit() else 2026

        return {
            "biodata": {
                "nim": student.nim,
                "nama_lengkap": student.nama_lengkap,
                "program_studi": student.program_studi.nama if student.program_studi else "-",
                "fakultas": student.program_studi.fakultas if student.program_studi else "-",
                "angkatan": angkatan,
            },
            "semesters": semesters_out,
            "summary": {
                "total_sks_lulus": total_sks_lulus,
                "ipk": f"{ipk:.2f}",
                "predikat": determine_predikat(ipk),
            },
        }
