import enum
from datetime import datetime, time, timezone
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Table,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.services.krs_exceptions import TransitionError


class KRSStatus(str, enum.Enum):
    DRAFT = "DRAFT"
    SUBMITTED = "SUBMITTED"
    APPROVED = "APPROVED"
    REVISION = "REVISION"


# Transition Table: (current_status, actor_role) -> allowed target statuses
KRS_TRANSITION_TABLE: dict[tuple[KRSStatus, str], set[KRSStatus]] = {
    (KRSStatus.DRAFT, "mahasiswa"): {KRSStatus.SUBMITTED},
    (KRSStatus.SUBMITTED, "dosen_pa"): {KRSStatus.APPROVED, KRSStatus.REVISION},
    (KRSStatus.REVISION, "mahasiswa"): {KRSStatus.SUBMITTED},
    (KRSStatus.SUBMITTED, "system"): {KRSStatus.REVISION},
    (KRSStatus.APPROVED, "system"): {KRSStatus.REVISION},
}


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
    semester: Mapped[str] = mapped_column(String(5), nullable=False)
    status: Mapped[KRSStatus] = mapped_column(
        Enum(KRSStatus, name="krs_status_enum", create_constraint=True),
        default=KRSStatus.DRAFT,
        nullable=False,
    )
    dosen_pa_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    submitted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    catatan_revisi: Mapped[str | None] = mapped_column(Text, nullable=True)

    __mapper_args__ = {"version_id_col": version}

    details: Mapped[list["KRSDetail"]] = relationship(
        "KRSDetail",
        back_populates="krs",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    audit_logs: Mapped[list["KRSAuditLog"]] = relationship(
        "KRSAuditLog",
        back_populates="krs",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    notifications: Mapped[list["KRSNotification"]] = relationship(
        "KRSNotification",
        back_populates="krs",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    def check_transition(self, target_state: KRSStatus, actor: str) -> None:
        """
        Memeriksa apakah transisi status dari state saat ini ke `target_state`
        diizinkan untuk `actor` ('mahasiswa' atau 'dosen_pa').
        """
        allowed = KRS_TRANSITION_TABLE.get((self.status, actor), set())
        if target_state not in allowed:
            raise TransitionError(
                f"Transisi tidak diizinkan untuk aktor '{actor}': "
                f"{self.status.value} ke {target_state.value}"
            )

    def transition(self, target_state: KRSStatus, actor: str) -> None:
        """
        Satu-satunya mekanisme yang diizinkan untuk mengubah `self.status`.
        """
        self.check_transition(target_state, actor)
        self.status = target_state
        self.updated_at = datetime.now(timezone.utc)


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
    kelas_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("kelas.id", ondelete="SET NULL"), nullable=True, index=True
    )
    nilai: Mapped[str | None] = mapped_column(
        String(2), ForeignKey("skala_nilai.huruf", name="fk_krs_detail_nilai"), nullable=True
    )

    krs: Mapped[KRS] = relationship("KRS", back_populates="details")
    matakuliah: Mapped[Matakuliah] = relationship("Matakuliah", lazy="joined")


class KRSAuditLog(Base):
    __tablename__ = "krs_audit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    krs_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("krs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    actor_role: Mapped[str] = mapped_column(String(30), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(50), nullable=False)
    from_status: Mapped[str] = mapped_column(String(20), nullable=False)
    to_status: Mapped[str] = mapped_column(String(20), nullable=False)
    catatan: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    krs: Mapped[KRS] = relationship("KRS", back_populates="audit_logs")


class KRSNotification(Base):
    __tablename__ = "krs_notification"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    krs_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("krs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    nim: Mapped[str] = mapped_column(String(12), nullable=False, index=True)
    pesan: Mapped[str] = mapped_column(Text, nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    krs: Mapped[KRS] = relationship("KRS", back_populates="notifications")


class SkalaNilai(Base):
    __tablename__ = "skala_nilai"

    huruf: Mapped[str] = mapped_column(String(2), primary_key=True)
    bobot: Mapped[Decimal] = mapped_column(Numeric(3, 2), nullable=False)
    lulus: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
