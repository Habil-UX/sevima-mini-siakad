from datetime import time

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Time,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Ruangan(Base):
    __tablename__ = "ruangan"
    __table_args__ = (
        CheckConstraint("kapasitas > 0", name="ck_ruangan_kapasitas_pos"),
    )

    kode: Mapped[str] = mapped_column(String(20), primary_key=True)
    kapasitas: Mapped[int] = mapped_column(Integer, nullable=False)

    jadwals: Mapped[list["Jadwal"]] = relationship("Jadwal", back_populates="ruangan")


class Dosen(Base):
    __tablename__ = "dosen"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    nidn: Mapped[str] = mapped_column(String(20), unique=True, nullable=False, index=True)
    nama: Mapped[str] = mapped_column(String(150), nullable=False)

    jadwals: Mapped[list["Jadwal"]] = relationship("Jadwal", back_populates="dosen")


class Kelas(Base):
    __tablename__ = "kelas"
    __table_args__ = (
        CheckConstraint("kuota > 0", name="ck_kelas_kuota_pos"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    kode_mk: Mapped[str] = mapped_column(
        String(20), ForeignKey("matakuliah.kode_mk", ondelete="RESTRICT"), nullable=False
    )
    nama_kelas: Mapped[str] = mapped_column(String(100), nullable=False)
    kuota: Mapped[int] = mapped_column(Integer, nullable=False)
    semester: Mapped[str] = mapped_column(String(5), nullable=False)

    jadwals: Mapped[list["Jadwal"]] = relationship(
        "Jadwal", back_populates="kelas", cascade="all, delete-orphan"
    )


class Jadwal(Base):
    __tablename__ = "jadwal"
    __table_args__ = (
        CheckConstraint("jam_mulai < jam_selesai", name="ck_jadwal_jam_valid"),
        CheckConstraint("hari >= 1 AND hari <= 6", name="ck_jadwal_hari_range"),
        Index("ix_jadwal_hari_ruangan", "hari", "ruangan_kode"),
        Index("ix_jadwal_hari_dosen", "hari", "dosen_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    kelas_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("kelas.id", ondelete="CASCADE"), nullable=False
    )
    ruangan_kode: Mapped[str] = mapped_column(
        String(20), ForeignKey("ruangan.kode", ondelete="RESTRICT"), nullable=False
    )
    dosen_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("dosen.id", ondelete="RESTRICT"), nullable=False
    )
    hari: Mapped[int] = mapped_column(Integer, nullable=False)  # 1=Senin .. 6=Sabtu
    jam_mulai: Mapped[time] = mapped_column(Time, nullable=False)
    jam_selesai: Mapped[time] = mapped_column(Time, nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    kelas: Mapped[Kelas] = relationship("Kelas", back_populates="jadwals", lazy="joined")
    ruangan: Mapped[Ruangan] = relationship("Ruangan", back_populates="jadwals", lazy="joined")
    dosen: Mapped[Dosen] = relationship("Dosen", back_populates="jadwals", lazy="joined")
