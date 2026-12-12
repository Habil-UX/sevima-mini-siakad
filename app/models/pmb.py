import enum
import re
from datetime import date, datetime, timezone

from sqlalchemy import Date, DateTime, Enum, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.database import Base

INDONESIA_PHONE_PATTERN = re.compile(r"^(\+62|62|0)8[1-9][0-9]{6,10}$")
EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


class JalurMasuk(str, enum.Enum):
    SNBP = "SNBP"
    SNBT = "SNBT"
    Mandiri = "Mandiri"


class StatusPendaftaran(str, enum.Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"


class ProgramStudi(Base):
    __tablename__ = "program_studi"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    kode: Mapped[str] = mapped_column(String(3), unique=True, nullable=False, index=True)
    nama: Mapped[str] = mapped_column(String(150), nullable=False)
    fakultas: Mapped[str] = mapped_column(String(150), nullable=False)

    pendaftar: Mapped[list["CalonMahasiswa"]] = relationship(
        "CalonMahasiswa", back_populates="program_studi"
    )


class JalurMasukModel(Base):
    __tablename__ = "jalur_masuk"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    nama: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)

    pendaftar: Mapped[list["CalonMahasiswa"]] = relationship(
        "CalonMahasiswa", back_populates="jalur_masuk"
    )


class NimCounter(Base):
    __tablename__ = "nim_counter"

    tahun: Mapped[int] = mapped_column(Integer, primary_key=True)
    kode_prodi: Mapped[str] = mapped_column(String(3), primary_key=True)
    last_number: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class CalonMahasiswa(Base):
    __tablename__ = "calon_mahasiswa"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    nama_lengkap: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    phone: Mapped[str] = mapped_column(String(15), nullable=False)
    tanggal_lahir: Mapped[date] = mapped_column(Date, nullable=False)
    alamat: Mapped[str] = mapped_column(Text, nullable=False)
    program_studi_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("program_studi.id", ondelete="RESTRICT"), nullable=False
    )
    jalur_masuk_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("jalur_masuk.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[StatusPendaftaran] = mapped_column(
        Enum(StatusPendaftaran, name="status_pendaftaran_enum", create_constraint=True),
        default=StatusPendaftaran.pending,
        nullable=False,
    )
    nim: Mapped[str | None] = mapped_column(String(12), unique=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    program_studi: Mapped[ProgramStudi] = relationship(
        "ProgramStudi", back_populates="pendaftar"
    )
    jalur_masuk: Mapped[JalurMasukModel] = relationship(
        "JalurMasukModel", back_populates="pendaftar"
    )

    @validates("email")
    def validate_email(self, _key: str, value: str) -> str:
        normalized = value.strip().lower()
        if not EMAIL_PATTERN.match(normalized):
            raise ValueError("Format email tidak valid")
        return normalized

    @validates("phone")
    def validate_phone(self, _key: str, value: str) -> str:
        cleaned = value.strip()
        if not INDONESIA_PHONE_PATTERN.match(cleaned):
            raise ValueError(
                "Format nomor telepon harus menggunakan format Indonesia yang valid "
                "(contoh: 081234567890 atau +6281234567890)"
            )
        return cleaned
