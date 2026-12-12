from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.models.pmb import CalonMahasiswa, JalurMasuk, ProgramStudi, StatusPendaftaran
from app.schemas.pmb import CalonMahasiswaCreate, PMBStatsResponse
from app.services.nim_generator import assign_nim_with_retry

DEFAULT_PROGRAM_STUDI = [
    {"kode": "001", "nama": "Teknik Informatika", "fakultas": "Fakultas Ilmu Komputer"},
    {"kode": "002", "nama": "Sistem Informasi", "fakultas": "Fakultas Ilmu Komputer"},
    {"kode": "003", "nama": "Teknik Elektro", "fakultas": "Fakultas Teknik"},
]


class DuplicateEmailError(Exception):
    pass


class ProgramStudiNotFoundError(Exception):
    pass


class PendaftarNotFoundError(Exception):
    pass


class InvalidStatusTransitionError(Exception):
    pass


class PMBService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def register(self, payload: CalonMahasiswaCreate) -> CalonMahasiswa:
        prodi = self.db.get(ProgramStudi, payload.program_studi_id)
        if prodi is None:
            raise ProgramStudiNotFoundError(
                f"Program studi dengan id {payload.program_studi_id} tidak ditemukan"
            )

        normalized_email = str(payload.email).strip().lower()
        existing = self.db.execute(
            select(CalonMahasiswa).where(CalonMahasiswa.email == normalized_email)
        ).scalar_one_or_none()
        if existing is not None:
            raise DuplicateEmailError(f"Email '{normalized_email}' sudah terdaftar")

        calon = CalonMahasiswa(
            nama_lengkap=payload.nama_lengkap,
            email=normalized_email,
            phone=payload.phone,
            tanggal_lahir=payload.tanggal_lahir,
            alamat=payload.alamat,
            program_studi_id=payload.program_studi_id,
            jalur_masuk=payload.jalur_masuk,
            status=StatusPendaftaran.pending,
        )
        self.db.add(calon)
        try:
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise DuplicateEmailError(f"Email '{normalized_email}' sudah terdaftar") from exc

        self.db.refresh(calon)
        return self.get_status(calon.id)

    def get_status(self, pendaftar_id: int) -> CalonMahasiswa:
        stmt = (
            select(CalonMahasiswa)
            .options(joinedload(CalonMahasiswa.program_studi))
            .where(CalonMahasiswa.id == pendaftar_id)
        )
        calon = self.db.execute(stmt).scalar_one_or_none()
        if calon is None:
            raise PendaftarNotFoundError(
                f"Calon mahasiswa dengan id {pendaftar_id} tidak ditemukan"
            )
        return calon

    def approve(
        self, pendaftar_id: int, tahun: int | None = None
    ) -> tuple[CalonMahasiswa, bool]:
        calon = self.get_status(pendaftar_id)

        if calon.status == StatusPendaftaran.rejected:
            raise InvalidStatusTransitionError(
                "Calon mahasiswa berstatus 'rejected' tidak dapat disetujui"
            )

        if calon.status == StatusPendaftaran.approved and calon.nim:
            return calon, True

        target_year = tahun if tahun is not None else datetime.now(timezone.utc).year
        assign_nim_with_retry(
            calon=calon,
            tahun=target_year,
            kode_prodi=calon.program_studi.kode,
            db=self.db,
        )
        return self.get_status(calon.id), False

    def get_stats(self) -> PMBStatsResponse:
        total = self.db.execute(select(func.count(CalonMahasiswa.id))).scalar_one()

        status_rows = self.db.execute(
            select(CalonMahasiswa.status, func.count(CalonMahasiswa.id)).group_by(
                CalonMahasiswa.status
            )
        ).all()
        by_status = {status.value: 0 for status in StatusPendaftaran}
        for status_val, count in status_rows:
            by_status[status_val.value] = count

        jalur_rows = self.db.execute(
            select(CalonMahasiswa.jalur_masuk, func.count(CalonMahasiswa.id)).group_by(
                CalonMahasiswa.jalur_masuk
            )
        ).all()
        by_jalur = {jalur.value: 0 for jalur in JalurMasuk}
        for jalur_val, count in jalur_rows:
            by_jalur[jalur_val.value] = count

        prodi_rows = self.db.execute(
            select(ProgramStudi.nama, func.count(CalonMahasiswa.id))
            .outerjoin(CalonMahasiswa, ProgramStudi.id == CalonMahasiswa.program_studi_id)
            .group_by(ProgramStudi.id, ProgramStudi.nama)
        ).all()
        by_prodi = {nama: count for nama, count in prodi_rows}

        return PMBStatsResponse(
            total_pendaftar=total,
            by_status=by_status,
            by_jalur_masuk=by_jalur,
            by_program_studi=by_prodi,
        )


def seed_default_program_studi(db: Session) -> int:
    existing_count = db.execute(select(func.count(ProgramStudi.id))).scalar_one()
    if existing_count > 0:
        return 0

    for item in DEFAULT_PROGRAM_STUDI:
        db.add(ProgramStudi(**item))
    db.commit()
    return len(DEFAULT_PROGRAM_STUDI)

