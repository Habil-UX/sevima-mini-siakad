import enum
import json
import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.krs import KRS, KRSDetail
from app.models.outbox import OutboxEvent

logger = logging.getLogger("sevima.schedule_notifications")


class EventType(str, enum.Enum):
    SCHEDULE_CHANGED = "SCHEDULE_CHANGED"
    SCHEDULE_DELETED = "SCHEDULE_DELETED"


@dataclass(frozen=True)
class ScheduleEvent:
    """Immutable event object agar observer tidak dapat memutasi state bersama."""

    event_id: str
    event_type: EventType
    before: dict | None
    after: dict | None

    @classmethod
    def create(
        cls,
        event_type: EventType,
        before: dict | None,
        after: dict | None,
    ) -> "ScheduleEvent":
        return cls(
            event_id=str(uuid.uuid4()),
            event_type=event_type,
            before=before,
            after=after,
        )

    def to_outbox_row(self) -> OutboxEvent:
        payload_dict = {
            "event_id": self.event_id,
            "event_type": self.event_type.value,
            "before": self.before,
            "after": self.after,
        }
        return OutboxEvent(
            event_id=self.event_id,
            event_type=self.event_type.value,
            payload=json.dumps(payload_dict),
            status="pending",
            attempts=0,
        )

    @classmethod
    def from_outbox_row(cls, row: OutboxEvent) -> "ScheduleEvent":
        data = json.loads(row.payload)
        return cls(
            event_id=data["event_id"],
            event_type=EventType(data["event_type"]),
            before=data.get("before"),
            after=data.get("after"),
        )


class NotificationChannel(Protocol):
    name: str

    def send(self, recipient: str, subject: str, body: str, key: str) -> bool: ...


class LogChannel:
    """Simulasi kanal EMAIL/SMS/PUSH via structured logger dengan deduplikasi idempotency key."""

    def __init__(self, name: str) -> None:
        self.name = name.upper()
        self.sent_keys: set[str] = set()
        self.sent_logs: list[dict[str, str]] = []

    def send(self, recipient: str, subject: str, body: str, key: str) -> bool:
        if key in self.sent_keys:
            return False
        self.sent_keys.add(key)
        entry = {
            "channel": self.name,
            "recipient": recipient,
            "subject": subject,
            "body": body,
            "key": key,
        }
        self.sent_logs.append(entry)
        logger.info("[%s] to=%s key=%s | %s: %s", self.name, recipient, key, subject, body)
        return True


class ScheduleObserver(Protocol):
    def update(self, event: ScheduleEvent) -> None: ...


class ScheduleSubject:
    """
    NotificationManager (Publisher) — mendaftarkan observer secara deduplikatif
    dan mengisolasi kegagalan tiap observer dengan try/except terpisah.
    """

    def __init__(self) -> None:
        self._observers: list[ScheduleObserver] = []

    def attach(self, observer: ScheduleObserver) -> None:
        if observer not in self._observers:
            self._observers.append(observer)

    def detach(self, observer: ScheduleObserver) -> None:
        if observer in self._observers:
            self._observers.remove(observer)

    def notify(self, event: ScheduleEvent) -> list[str]:
        failed: list[str] = []
        # Iterasi atas salinan list agar aman bila observer melakukan detach di tengah loop
        for observer in list(self._observers):
            try:
                observer.update(event)
            except Exception as exc:
                obs_name = type(observer).__name__
                logger.exception("Observer %s gagal memproses event %s: %s", obs_name, event.event_id, exc)
                failed.append(obs_name)
        return failed


class StudentObserver:
    def __init__(
        self,
        participant_lookup: Callable[[int], list[str]],
        channels: list[NotificationChannel],
    ) -> None:
        self._participant_lookup = participant_lookup
        self._channels = channels

    def update(self, event: ScheduleEvent) -> None:
        snapshot = event.after if event.after is not None else event.before
        if not snapshot or "kelas_id" not in snapshot:
            return
        nims = self._participant_lookup(snapshot["kelas_id"])
        for nim in nims:
            for ch in self._channels:
                key = f"{event.event_id}:student:{nim}:{ch.name}"
                ch.send(
                    recipient=nim,
                    subject=f"Perubahan Jadwal ({event.event_type.value})",
                    body=f"Jadwal kelas {snapshot['kelas_id']} berubah/dihapus: {snapshot}",
                    key=key,
                )


class LecturerObserver:
    def __init__(self, channels: list[NotificationChannel]) -> None:
        self._channels = channels

    def update(self, event: ScheduleEvent) -> None:
        dosen_ids: set[int] = set()
        if event.after and "dosen_id" in event.after:
            dosen_ids.add(event.after["dosen_id"])
        # Jika dosen pengampu diganti, dosen sebelumnya juga wajib diberitahu
        if event.before and "dosen_id" in event.before:
            dosen_ids.add(event.before["dosen_id"])

        for dosen_id in sorted(dosen_ids):
            for ch in self._channels:
                key = f"{event.event_id}:lecturer:{dosen_id}:{ch.name}"
                ch.send(
                    recipient=f"dosen-{dosen_id}",
                    subject=f"Notifikasi Dosen ({event.event_type.value})",
                    body=f"Perubahan jadwal dosen #{dosen_id}: before={event.before}, after={event.after}",
                    key=key,
                )


class AdminObserver:
    def __init__(self, channels: list[NotificationChannel]) -> None:
        self._channels = channels

    def update(self, event: ScheduleEvent) -> None:
        for ch in self._channels:
            key = f"{event.event_id}:admin:{ch.name}"
            ch.send(
                recipient="admin_akademik",
                subject=f"Ringkasan Perubahan Jadwal ({event.event_type.value})",
                body=f"Event {event.event_id}: before={event.before}, after={event.after}",
                key=key,
            )


class OutboxDispatcher:
    MAX_ATTEMPTS = 5

    def run(self, db: Session, subject: ScheduleSubject) -> int:
        dialect_name = db.bind.dialect.name if db.bind is not None else "sqlite"
        stmt = (
            select(OutboxEvent)
            .where(OutboxEvent.status == "pending")
            .order_by(OutboxEvent.id.asc())
        )
        if dialect_name != "sqlite":
            stmt = stmt.with_for_update(skip_locked=True)

        rows = db.execute(stmt).scalars().all()
        processed = 0
        for row in rows:
            event = ScheduleEvent.from_outbox_row(row)
            failed = subject.notify(event)
            row.attempts += 1
            if not failed:
                row.status = "sent"
            elif row.attempts >= self.MAX_ATTEMPTS:
                row.status = "failed"
            processed += 1

        if processed > 0:
            db.commit()
        return processed


def create_default_schedule_subject(
    db_factory: Callable[[], Session],
) -> tuple[ScheduleSubject, list[LogChannel]]:
    """
    Wire 3 observers + 3 simulated channels (EMAIL, SMS, PUSH) SEKALI saat startup aplikasi
    (bukan di dalam FastAPI request handler agar tidak terjadi memory leak / duplikasi).
    """
    channels = [LogChannel("EMAIL"), LogChannel("SMS"), LogChannel("PUSH")]

    def _lookup_nims(kelas_id: int) -> list[str]:
        session = db_factory()
        try:
            stmt = (
                select(KRS.nim)
                .join(KRSDetail, KRSDetail.krs_id == KRS.id)
                .where(KRSDetail.kelas_id == kelas_id)
                .distinct()
            )
            return list(session.execute(stmt).scalars().all())
        finally:
            session.close()

    subject = ScheduleSubject()
    subject.attach(StudentObserver(_lookup_nims, channels))
    subject.attach(LecturerObserver(channels))
    subject.attach(AdminObserver(channels))
    return subject, channels
