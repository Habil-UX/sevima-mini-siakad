import logging
from datetime import time

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.jadwal import Dosen, Jadwal, Kelas, Ruangan
from app.models.krs import KRSDetail
from app.observers.schedule_observer import (
    EventType,
    OutboxDispatcher,
    ScheduleEvent,
    ScheduleSubject,
)
from app.schemas.jadwal import JadwalPayload
from app.services.conflict_detector import (
    Conflict,
    detect_schedule_conflict,
    make_conflict,
)
from app.services.krs_invalidator import invalidate_affected_krs
from app.services.scheduling_exceptions import (
    CapacityError,
    ScheduleConflictError,
    ScheduleNotFoundError,
)

logger = logging.getLogger("sevima.scheduling_service")


def _snapshot_jadwal(jadwal: Jadwal) -> dict:
    return {
        "id": jadwal.id,
        "kelas_id": jadwal.kelas_id,
        "ruangan_kode": jadwal.ruangan_kode,
        "dosen_id": jadwal.dosen_id,
        "hari": jadwal.hari,
        "jam_mulai": jadwal.jam_mulai.strftime("%H:%M:%S"),
        "jam_selesai": jadwal.jam_selesai.strftime("%H:%M:%S"),
        "sequence": jadwal.sequence,
    }


class SchedulingService:
    """
    Service layer untuk manajemen jadwal kuliah & ruangan.
    Menerapkan:
    1. Pessimistic locking berurutan tetap (Ruangan -> Dosen) untuk mencegah deadlock.
    2. Query bentrok SQL (menggunakan composite index hari+ruangan & hari+dosen).
    3. Capacity check max(kelas.kuota, enrolled_count) <= ruangan.kapasitas.
    4. Penambahan objek ke session dilakukan TERAKHIR sebelum commit (anti-autoflush self-conflict).
    """

    def __init__(
        self, db: Session, subject: ScheduleSubject | None = None
    ) -> None:
        self.db = db
        self.subject = subject
        self._dispatcher = OutboxDispatcher()

    def _dispatch_after_commit(self) -> None:
        """Dipanggil SETELAH commit(); kegagalan dispatcher tidak pernah me-rollback jadwal."""
        if self.subject is None:
            return
        try:
            self._dispatcher.run(self.db, self.subject)
        except Exception as exc:
            logger.exception("OutboxDispatcher gagal setelah commit jadwal: %s", exc)

    def _lock_room_and_lecturer(
        self, ruangan_kode: str, dosen_id: int
    ) -> tuple[Ruangan, Dosen]:
        dialect_name = self.db.bind.dialect.name if self.db.bind is not None else "sqlite"

        # Selalu kunci Ruangan dulu, lalu Dosen (urutan tetap anti-deadlock)
        room_stmt = select(Ruangan).where(Ruangan.kode == ruangan_kode)
        dosen_stmt = select(Dosen).where(Dosen.id == dosen_id)
        if dialect_name != "sqlite":
            room_stmt = room_stmt.with_for_update()
            dosen_stmt = dosen_stmt.with_for_update()

        ruangan = self.db.execute(room_stmt).scalar_one_or_none()
        if ruangan is None:
            raise ScheduleNotFoundError(f"Ruangan '{ruangan_kode}' tidak ditemukan")

        dosen = self.db.execute(dosen_stmt).scalar_one_or_none()
        if dosen is None:
            raise ScheduleNotFoundError(f"Dosen dengan id {dosen_id} tidak ditemukan")

        return ruangan, dosen

    def _check_sql_conflicts(
        self, payload: JadwalPayload, exclude_jadwal_id: int | None = None
    ) -> list[Conflict]:
        stmt = select(Jadwal).where(
            Jadwal.hari == payload.hari,
            Jadwal.jam_mulai < payload.jam_selesai,
            Jadwal.jam_selesai > payload.jam_mulai,
            or_(
                Jadwal.ruangan_kode == payload.ruangan_kode,
                Jadwal.dosen_id == payload.dosen_id,
            ),
        )
        if exclude_jadwal_id is not None:
            stmt = stmt.where(Jadwal.id != exclude_jadwal_id)

        overlapping = self.db.execute(stmt).scalars().all()
        target_id = exclude_jadwal_id if exclude_jadwal_id is not None else 0
        conflicts: list[Conflict] = []
        for other in overlapping:
            if other.ruangan_kode == payload.ruangan_kode:
                conflicts.append(make_conflict("room_conflict", target_id, other.id))
            if other.dosen_id == payload.dosen_id:
                conflicts.append(make_conflict("lecturer_conflict", target_id, other.id))
        return conflicts

    def _check_capacity(self, kelas: Kelas, ruangan: Ruangan) -> None:
        enrolled_count = self.db.execute(
            select(func.count(KRSDetail.id)).where(KRSDetail.kelas_id == kelas.id)
        ).scalar_one()
        required_seats = max(kelas.kuota, enrolled_count)
        if required_seats > ruangan.kapasitas:
            raise CapacityError(
                f"Kapasitas ruangan {ruangan.kode} ({ruangan.kapasitas} kursi) tidak mencukupi "
                f"untuk kebutuhan kelas '{kelas.nama_kelas}' ({required_seats} kursi: "
                f"kuota={kelas.kuota}, enrolled={enrolled_count})"
            )

    def _save_schedule(
        self, payload: JadwalPayload, existing: Jadwal | None = None
    ) -> Jadwal:
        try:
            # 1. Pessimistic lock urutan tetap: Ruangan -> Dosen
            ruangan, dosen = self._lock_room_and_lecturer(
                payload.ruangan_kode, payload.dosen_id
            )

            kelas = self.db.get(Kelas, payload.kelas_id)
            if kelas is None:
                raise ScheduleNotFoundError(f"Kelas dengan id {payload.kelas_id} tidak ditemukan")

            # 2. Query bentrok SQL (mengecualikan ID sendiri saat update)
            exclude_id = existing.id if existing is not None else None
            conflicts = self._check_sql_conflicts(payload, exclude_jadwal_id=exclude_id)
            if conflicts:
                raise ScheduleConflictError(conflicts)

            # 3. Capacity check (<= diizinkan, mis. 40/40)
            self._check_capacity(kelas, ruangan)

            # 4. Assign / session.add() TERAKHIR (mencegah autoflush self-conflict)
            before_snap = _snapshot_jadwal(existing) if existing is not None else None
            if existing is None:
                jadwal = Jadwal(
                    kelas_id=kelas.id,
                    ruangan_kode=ruangan.kode,
                    dosen_id=dosen.id,
                    hari=payload.hari,
                    jam_mulai=payload.jam_mulai,
                    jam_selesai=payload.jam_selesai,
                    sequence=0,
                )
                self.db.add(jadwal)
            else:
                existing.kelas_id = kelas.id
                existing.ruangan_kode = ruangan.kode
                existing.dosen_id = dosen.id
                existing.hari = payload.hari
                existing.jam_mulai = payload.jam_mulai
                existing.jam_selesai = payload.jam_selesai
                existing.sequence += 1
                jadwal = existing
                self.db.flush()

                # 5. Invalidate KRS terdampak (dalam transaksi yang sama, tanpa commit)
                invalidate_affected_krs(
                    self.db,
                    kelas_id=jadwal.kelas_id,
                    reason=(
                        f"Jadwal kelas #{jadwal.kelas_id} berubah ke hari {jadwal.hari} "
                        f"{jadwal.jam_mulai.strftime('%H:%M')}-{jadwal.jam_selesai.strftime('%H:%M')} "
                        f"di ruang {jadwal.ruangan_kode}"
                    ),
                )
                # 6. Catat event ke Transactional Outbox (masih dalam 1 transaksi)
                event = ScheduleEvent.create(
                    event_type=EventType.SCHEDULE_CHANGED,
                    before=before_snap,
                    after=_snapshot_jadwal(jadwal),
                )
                self.db.add(event.to_outbox_row())

            self.db.commit()
            self.db.refresh(jadwal)
        except Exception:
            self.db.rollback()
            raise

        # 7. Dispatch Outbox SETELAH commit berhasil
        if existing is not None:
            self._dispatch_after_commit()
        return jadwal

    def create_jadwal(self, payload: JadwalPayload) -> Jadwal:
        return self._save_schedule(payload, existing=None)

    def update_jadwal(self, jadwal_id: int, payload: JadwalPayload) -> Jadwal:
        existing = self.db.get(Jadwal, jadwal_id)
        if existing is None:
            raise ScheduleNotFoundError(f"Jadwal dengan id {jadwal_id} tidak ditemukan")
        return self._save_schedule(payload, existing=existing)

    def delete_jadwal(self, jadwal_id: int) -> None:
        try:
            jadwal = self.db.get(Jadwal, jadwal_id)
            if jadwal is None:
                raise ScheduleNotFoundError(f"Jadwal dengan id {jadwal_id} tidak ditemukan")
            before_snap = _snapshot_jadwal(jadwal)
            kelas_id = jadwal.kelas_id

            invalidate_affected_krs(
                self.db,
                kelas_id=kelas_id,
                reason=f"Jadwal #{jadwal_id} untuk kelas #{kelas_id} telah dihapus",
            )
            event = ScheduleEvent.create(
                event_type=EventType.SCHEDULE_DELETED,
                before=before_snap,
                after=None,
            )
            self.db.add(event.to_outbox_row())
            self.db.delete(jadwal)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        self._dispatch_after_commit()

    def get_all_conflicts(self) -> list[Conflict]:
        all_schedules = self.db.execute(select(Jadwal)).scalars().all()
        return detect_schedule_conflict(all_schedules)


def seed_default_jadwal_data(db: Session, include_intentional_conflicts: bool = True) -> dict[str, int]:
    """
    Seed data awal Ruangan, Dosen, Kelas, dan Jadwal.
    Secara default menyertakan 2 bentrok sengaja (room_conflict & lecturer_conflict)
    untuk mendemonstrasikan endpoint GET /api/schedules/conflicts.
    """
    seeded_rooms = 0
    if db.execute(select(func.count(Ruangan.kode))).scalar_one() == 0:
        db.add_all(
            [
                Ruangan(kode="A101", kapasitas=40),
                Ruangan(kode="A102", kapasitas=30),
                Ruangan(kode="LAB1", kapasitas=25),
            ]
        )
        seeded_rooms = 3

    seeded_dosen = 0
    if db.execute(select(func.count(Dosen.id))).scalar_one() == 0:
        db.add_all(
            [
                Dosen(id=1, nidn="0011018501", nama="Dr. Budi Raharjo"),
                Dosen(id=2, nidn="0022028602", nama="Dr. Siti Aminah"),
                Dosen(id=3, nidn="0033038703", nama="Dr. Andi Saputra"),
            ]
        )
        seeded_dosen = 3

    db.flush()

    seeded_kelas = 0
    if db.execute(select(func.count(Kelas.id))).scalar_one() == 0:
        db.add_all(
            [
                Kelas(id=1, kode_mk="IF101", nama_kelas="Kalkulus I - A", kuota=40, semester="20252"),
                Kelas(id=2, kode_mk="IF103", nama_kelas="Dasar Pemrograman - A", kuota=30, semester="20252"),
                Kelas(id=3, kode_mk="IF202", nama_kelas="Basis Data - A", kuota=25, semester="20252"),
                Kelas(id=4, kode_mk="IF203", nama_kelas="Pemrograman Web - A", kuota=35, semester="20252"),
            ]
        )
        seeded_kelas = 4

    db.flush()

    seeded_jadwal = 0
    if db.execute(select(func.count(Jadwal.id))).scalar_one() == 0:
        base_jadwals = [
            Jadwal(kelas_id=1, ruangan_kode="A101", dosen_id=1, hari=1, jam_mulai=time(8, 0), jam_selesai=time(9, 40)),
            Jadwal(kelas_id=2, ruangan_kode="A102", dosen_id=2, hari=1, jam_mulai=time(9, 40), jam_selesai=time(11, 20)),
        ]
        if include_intentional_conflicts:
            # Intentional room_conflict (A101 Senin 08:30-10:00 bentrok dgn jadwal #1)
            base_jadwals.append(
                Jadwal(kelas_id=3, ruangan_kode="A101", dosen_id=3, hari=1, jam_mulai=time(8, 30), jam_selesai=time(10, 0))
            )
            # Intentional lecturer_conflict (Dosen 1 Senin 09:00-10:30 di LAB1 bentrok dgn jadwal #1)
            base_jadwals.append(
                Jadwal(kelas_id=3, ruangan_kode="LAB1", dosen_id=1, hari=1, jam_mulai=time(9, 0), jam_selesai=time(10, 30))
            )
        db.add_all(base_jadwals)
        seeded_jadwal = len(base_jadwals)

    if any((seeded_rooms, seeded_dosen, seeded_kelas, seeded_jadwal)):
        db.commit()

    return {
        "ruangan": seeded_rooms,
        "dosen": seeded_dosen,
        "kelas": seeded_kelas,
        "jadwal": seeded_jadwal,
    }
