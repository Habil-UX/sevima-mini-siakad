from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.pmb import CalonMahasiswa, NimCounter, StatusPendaftaran


def generate_nim(tahun: int, kode_prodi: str, db: Session) -> str:
    """
    Generate NIM unik secara sequential menggunakan tabel counter di database
    (nim_counter) dengan row-level locking (SELECT ... FOR UPDATE).

    Catatan arsitektur (Minggu 4):
    - Tidak menggunakan threading.Lock Python karena tidak melindungi multi-worker/multi-process.
    - Tidak memanggil db.commit() di sini; hanya db.flush() agar seluruh alur
      approve() berjalan dalam SATU transaksi atomik (commit/rollback di service).

    Format: [Tahun:4][Kode Prodi:3]-[Running Number:4]
    Contoh: 2026001-0001
    """
    if not (1900 <= tahun <= 2999):
        raise ValueError("Tahun harus berupa 4 digit angka yang valid")

    kode = kode_prodi.strip()
    if len(kode) != 3 or not kode.isdigit():
        raise ValueError("Kode program studi harus berupa 3 digit angka (contoh: '001')")

    dialect_name = db.bind.dialect.name if db.bind is not None else "sqlite"

    stmt = select(NimCounter).where(
        NimCounter.tahun == tahun,
        NimCounter.kode_prodi == kode,
    )
    if dialect_name != "sqlite":
        stmt = stmt.with_for_update()

    counter = db.execute(stmt).scalar_one_or_none()
    if counter is None:
        # Eksplisit set last_number=0 karena default kolom baru berlaku saat INSERT
        counter = NimCounter(tahun=tahun, kode_prodi=kode, last_number=0)
        db.add(counter)

    next_number = counter.last_number + 1
    if next_number > 9999:
        raise ValueError(
            f"Nomor urut NIM untuk tahun {tahun} prodi {kode} telah mencapai batas maksimum 9999"
        )

    counter.last_number = next_number
    # Flush (bukan commit) agar tetap dalam satu transaksi atomik dengan approve()
    db.flush()

    return f"{tahun:04d}{kode}-{next_number:04d}"


def assign_nim_with_retry(
    calon: CalonMahasiswa,
    tahun: int,
    kode_prodi: str,
    db: Session,
    max_retries: int = 3,
) -> str:
    """
    Menetapkan NIM ke CalonMahasiswa secara atomik & idempotent dengan mekanisme
    retry pada IntegrityError (safety net untuk race condition pembuatan counter pertama
    atau bentrok UNIQUE constraint kolom nim).
    """
    if calon.status == StatusPendaftaran.approved and calon.nim:
        return calon.nim

    for attempt in range(max_retries):
        try:
            new_nim = generate_nim(tahun=tahun, kode_prodi=kode_prodi, db=db)
            calon.status = StatusPendaftaran.approved
            calon.nim = new_nim
            calon.approved_at = datetime.now(timezone.utc)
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
