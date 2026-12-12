import threading
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.pmb import CalonMahasiswa, StatusPendaftaran

_NIM_PROCESS_LOCK = threading.Lock()


def generate_nim(tahun: int, kode_prodi: str, db: Session) -> str:
    """
    Generate NIM unik secara sequential dan thread-safe.

    Format: [Tahun:4][Kode Prodi:3]-[Running Number:4]
    Contoh: 2026001-0001
    """
    if not (1900 <= tahun <= 2999):
        raise ValueError("Tahun harus berupa 4 digit angka yang valid")

    kode = kode_prodi.strip()
    if len(kode) != 3 or not kode.isdigit():
        raise ValueError("Kode program studi harus berupa 3 digit angka (contoh: '001')")

    prefix = f"{tahun:04d}{kode}-"
    dialect_name = db.bind.dialect.name if db.bind is not None else "sqlite"

    with _NIM_PROCESS_LOCK:
        stmt = (
            select(CalonMahasiswa.nim)
            .where(CalonMahasiswa.nim.like(f"{prefix}%"))
            .order_by(CalonMahasiswa.nim.desc())
            .limit(1)
        )

        # Row-level locking pada PostgreSQL/MySQL; pada SQLite gunakan transaksi
        # standar SQLAlchemy + _NIM_PROCESS_LOCK + retry pada IntegrityError.
        if dialect_name != "sqlite":
            stmt = stmt.with_for_update()

        last_nim = db.execute(stmt).scalar_one_or_none()

        if last_nim is None:
            next_number = 1
        else:
            last_sequence = int(last_nim.split("-")[1])
            next_number = last_sequence + 1

        if next_number > 9999:
            raise ValueError(f"Nomor urut NIM untuk prefix {prefix} telah mencapai batas maksimum 9999")

        return f"{prefix}{next_number:04d}"


def assign_nim_with_retry(
    calon: CalonMahasiswa,
    tahun: int,
    kode_prodi: str,
    db: Session,
    max_retries: int = 5,
) -> str:
    """
    Menetapkan NIM ke CalonMahasiswa secara idempotent dengan retry jika terjadi
    IntegrityError akibat race condition pada concurrent approval.
    """
    if calon.status == StatusPendaftaran.approved and calon.nim:
        return calon.nim

    for attempt in range(max_retries):
        new_nim = generate_nim(tahun=tahun, kode_prodi=kode_prodi, db=db)
        calon.status = StatusPendaftaran.approved
        calon.nim = new_nim
        calon.approved_at = datetime.now(timezone.utc)
        try:
            db.commit()
            db.refresh(calon)
            return calon.nim
        except IntegrityError:
            db.rollback()
            db.refresh(calon)
            if calon.status == StatusPendaftaran.approved and calon.nim:
                return calon.nim
            if attempt == max_retries - 1:
                raise

    raise RuntimeError("Gagal menghasilkan NIM unik setelah beberapa percobaan")
