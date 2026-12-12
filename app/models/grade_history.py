from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class GradeHistory(Base):
    """
    Append-only audit trail untuk setiap input & perubahan nilai pada krs_detail.
    Jangan pernah melakukan UPDATE atau DELETE pada baris tabel ini.
    """

    __tablename__ = "grade_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    grade_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("krs_detail.id", ondelete="CASCADE"), nullable=False, index=True
    )
    nilai_lama: Mapped[str | None] = mapped_column(String(2), nullable=True)
    nilai_baru: Mapped[str] = mapped_column(String(2), nullable=False)
    changed_by: Mapped[int] = mapped_column(
        Integer, ForeignKey("dosen.id", ondelete="RESTRICT"), nullable=False
    )
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
