import enum
from datetime import time

from sqlalchemy import (
    CheckConstraint,
    Column,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Table,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class KRSStatus(str, enum.Enum):
    DRAFT = "DRAFT"
    SUBMITTED = "SUBMITTED"
    APPROVED = "APPROVED"
    REVISION = "REVISION"


prerequisite_table = Table(
    "prerequisite",
    Base.metadata,
    Column(
        "kode_mk",
        String(20),
        ForeignKey("matakuliah.kode_mk", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "kode_prasyarat",
        String(20),
        ForeignKey("matakuliah.kode_mk", ondelete="CASCADE"),
        primary_key=True,
    ),
)


class Matakuliah(Base):
    __tablename__ = "matakuliah"
    __table_args__ = (
        CheckConstraint("sks >= 1 AND sks <= 4", name="ck_matakuliah_sks_range"),
        CheckConstraint("hari >= 1 AND hari <= 6", name="ck_matakuliah_hari_range"),
        CheckConstraint("jam_mulai < jam_selesai", name="ck_matakuliah_jam_valid"),
    )

    kode_mk: Mapped[str] = mapped_column(String(20), primary_key=True)
    nama: Mapped[str] = mapped_column(String(150), nullable=False)
    sks: Mapped[int] = mapped_column(Integer, nullable=False)
    hari: Mapped[int] = mapped_column(Integer, nullable=False)  # 1=Senin .. 6=Sabtu
    jam_mulai: Mapped[time] = mapped_column(Time, nullable=False)
    jam_selesai: Mapped[time] = mapped_column(Time, nullable=False)

    prasyarat: Mapped[list["Matakuliah"]] = relationship(
        "Matakuliah",
        secondary=prerequisite_table,
        primaryjoin=kode_mk == prerequisite_table.c.kode_mk,
        secondaryjoin=kode_mk == prerequisite_table.c.kode_prasyarat,
        lazy="selectin",
    )


class KRS(Base):
    __tablename__ = "krs"
    __table_args__ = (
        UniqueConstraint("nim", "semester", name="uq_krs_nim_semester"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    nim: Mapped[str] = mapped_column(
        String(12), ForeignKey("calon_mahasiswa.nim", ondelete="RESTRICT"), nullable=False
    )
    semester: Mapped[str] = mapped_column(String(5), nullable=False)  # contoh: "20251"
    status: Mapped[KRSStatus] = mapped_column(
        Enum(KRSStatus, name="krs_status_enum", create_constraint=True),
        default=KRSStatus.DRAFT,
        nullable=False,
    )
    dosen_pa_id: Mapped[int | None] = mapped_column(Integer, nullable=True)

    details: Mapped[list["KRSDetail"]] = relationship(
        "KRSDetail",
        back_populates="krs",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class KRSDetail(Base):
    __tablename__ = "krs_detail"
    __table_args__ = (
        UniqueConstraint("krs_id", "kode_mk", name="uq_krs_detail_krs_mk"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    krs_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("krs.id", ondelete="CASCADE"), nullable=False
    )
    kode_mk: Mapped[str] = mapped_column(
        String(20), ForeignKey("matakuliah.kode_mk", ondelete="RESTRICT"), nullable=False
    )
    nilai: Mapped[str | None] = mapped_column(String(2), nullable=True)

    krs: Mapped[KRS] = relationship("KRS", back_populates="details")
    matakuliah: Mapped[Matakuliah] = relationship("Matakuliah", lazy="joined")


class SkalaNilai(Base):
    __tablename__ = "skala_nilai"

    huruf: Mapped[str] = mapped_column(String(2), primary_key=True)
    bobot: Mapped[float] = mapped_column(Float, nullable=False)
