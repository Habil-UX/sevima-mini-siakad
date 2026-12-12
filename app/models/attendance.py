import enum
from datetime import datetime, timezone

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class AttendanceStatus(str, enum.Enum):
    hadir = "hadir"
    terlambat = "terlambat"
    alpha = "alpha"


class AttendanceSession(Base):
    __tablename__ = "attendance_session"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    schedule_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("jadwal.id", ondelete="CASCADE"), nullable=False, index=True
    )
    session_token_jti: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class AttendanceRecord(Base):
    __tablename__ = "attendance_record"
    __table_args__ = (
        UniqueConstraint("session_id", "nim", name="uq_attendance_session_nim"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    session_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("attendance_session.id", ondelete="CASCADE"), nullable=False, index=True
    )
    schedule_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("jadwal.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kelas_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("kelas.id", ondelete="CASCADE"), nullable=False, index=True
    )
    nim: Mapped[str] = mapped_column(
        String(12), ForeignKey("calon_mahasiswa.nim", ondelete="RESTRICT"), nullable=False, index=True
    )
    status: Mapped[AttendanceStatus] = mapped_column(
        Enum(AttendanceStatus, name="attendance_status_enum", create_constraint=True),
        nullable=False,
    )
    scanned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
