import json
from datetime import time

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.jadwal import Jadwal
from app.models.krs import KRS, KRSDetail, KRSStatus
from app.models.outbox import OutboxEvent
from app.observers.schedule_observer import (
    AdminObserver,
    EventType,
    LecturerObserver,
    LogChannel,
    ScheduleEvent,
    ScheduleSubject,
    StudentObserver,
)
from app.schemas.jadwal import JadwalPayload
from app.services.ai_rescheduler import AIReschedulingService
from app.services.scheduling_service import SchedulingService


class SpyObserver:
    def __init__(self) -> None:
        self.received: list[ScheduleEvent] = []

    def update(self, event: ScheduleEvent) -> None:
        self.received.append(event)


class BrokenObserver:
    def update(self, _event: ScheduleEvent) -> None:
        raise RuntimeError("Simulated email gateway crash")


class FakeLLMClient:
    def __init__(self, raw_response: str) -> None:
        self.raw_response = raw_response

    def complete(self, _prompt: str) -> str:
        return self.raw_response


def test_observer_deduplicated_attach() -> None:
    """Test 1 (Unit, no DB): Attach SpyObserver 2x -> hanya menerima tepat 1 event."""
    subject = ScheduleSubject()
    spy = SpyObserver()
    subject.attach(spy)
    subject.attach(spy)  # Duplikat sengaja

    event = ScheduleEvent.create(EventType.SCHEDULE_CHANGED, before={"id": 1}, after={"id": 1})
    failed = subject.notify(event)

    assert failed == []
    assert len(spy.received) == 1
    subject.detach(spy)
    subject.notify(event)
    assert len(spy.received) == 1


def test_observer_fault_isolation() -> None:
    """Test 2 (Unit, no DB): BrokenObserver pertama tidak membungkam SpyObserver kedua."""
    subject = ScheduleSubject()
    broken = BrokenObserver()
    spy = SpyObserver()
    subject.attach(broken)
    subject.attach(spy)

    event = ScheduleEvent.create(EventType.SCHEDULE_CHANGED, before={"id": 1}, after={"id": 1})
    failed = subject.notify(event)

    assert failed == ["BrokenObserver"]
    assert len(spy.received) == 1


def test_schedule_change_invalidates_approved_krs_and_writes_outbox(
    client: TestClient, db_session: Session
) -> None:
    """
    Test 3 (Integration): Ubah jadwal kelas pada KRS APPROVED milik Rina ->
    KRS kembali ke REVISION, 1 baris Outbox tercatat & terkirim (sent),
    dosen lama & dosen baru keduanya diberitahu, dan sequence jadwal naik.
    """
    # 1. Buat mahasiswa Rina & approve PMB
    reg = client.post(
        "/api/pmb/register",
        json={
            "nama_lengkap": "Rina Kartika",
            "email": "rina.kartika@example.com",
            "phone": "081234567890",
            "tanggal_lahir": "2005-06-20",
            "alamat": "Jl. Asia Afrika No. 8, Bandung",
            "program_studi_id": 1,
            "jalur_masuk_id": 1,
        },
    )
    nim = client.put(f"/api/pmb/approve/{reg.json()['id']}").json()["data"]["nim"]

    # 2. Buat KRS APPROVED milik Rina mengambil kelas_id=1 (IF101)
    krs = KRS(nim=nim, semester="20252", status=KRSStatus.APPROVED, dosen_pa_id=101)
    db_session.add(krs)
    db_session.flush()
    db_session.add(KRSDetail(krs_id=krs.id, kode_mk="IF101", kelas_id=1))
    db_session.commit()

    # 3. Buat subject dengan 3 simulated channels (EMAIL, SMS, PUSH)
    channels = [LogChannel("EMAIL"), LogChannel("SMS"), LogChannel("PUSH")]
    subject = ScheduleSubject()
    subject.attach(StudentObserver(lambda _kelas_id: [nim], channels))
    subject.attach(LecturerObserver(channels))
    subject.attach(AdminObserver(channels))

    # 4. Update jadwal #1 (kelas_id=1, dosen_id berubah dari 1 -> 2, pindah ke Kamis 13:00-14:40 A101)
    service = SchedulingService(db_session, subject=subject)
    updated = service.update_jadwal(
        1,
        JadwalPayload(
            kelas_id=1,
            ruangan_kode="A101",
            dosen_id=2,
            hari=4,
            jam_mulai=time(13, 0),
            jam_selesai=time(14, 40),
        ),
    )
    assert updated.sequence == 1

    # 5. Verifikasi KRS Rina kembali ke REVISION (melalui aktor system)
    db_session.refresh(krs)
    assert krs.status == KRSStatus.REVISION
    assert "berubah" in (krs.catatan_revisi or "").lower()

    # 6. Verifikasi 1 baris Outbox tercatat dan berstatus 'sent'
    outbox_rows = db_session.execute(select(OutboxEvent)).scalars().all()
    assert len(outbox_rows) == 1
    assert outbox_rows[0].status == "sent"
    assert outbox_rows[0].attempts == 1

    # 7. Verifikasi 3 channel menulis log (student Rina, dosen-1 lama, dosen-2 baru, admin_akademik)
    for ch in channels:
        recipients = {entry["recipient"] for entry in ch.sent_logs}
        assert nim in recipients
        assert "dosen-1" in recipients
        assert "dosen-2" in recipients
        assert "admin_akademik" in recipients


def test_ai_rescheduler_4_stage_validation_filter(db_session: Session) -> None:
    """
    Test 4 (AI Filter dengan FakeLLMClient):
    Fake LLM mengembalikan 3 saran:
      1) Valid (Kamis 08:00-09:40 di A101, tidak bentrok, kapasitas cukup)
      2) Ruangan tidak ada ('Z999') -> gugur di Stage 3
      3) Slot bentrok dengan jadwal #2 (Senin 09:40-11:20 di A102) -> gugur di Stage 4
    Harus tepat 1 saran valid yang lolos!
    """
    crafted_output = "Berikut saran terbaik:\n" + json.dumps(
        [
            {
                "hari": 4,
                "jam_mulai": "08:00:00",
                "jam_selesai": "09:40:00",
                "ruangan": "A101",
                "reason": "Slot pagi bebas bentrok dengan kapasitas memadai",
            },
            {
                "hari": 4,
                "jam_mulai": "09:40:00",
                "jam_selesai": "11:20:00",
                "ruangan": "Z999",
                "reason": "Ruangan fiktif halusinasi AI",
            },
            {
                "hari": 1,
                "jam_mulai": "09:40:00",
                "jam_selesai": "11:20:00",
                "ruangan": "A102",
                "reason": "Bentrok dengan jadwal #2 di A102",
            },
        ]
    )
    rescheduler = AIReschedulingService(db_session, llm_client=FakeLLMClient(crafted_output))
    suggestions = rescheduler.suggest_alternatives(jadwal_id=3)

    assert len(suggestions) == 1
    assert suggestions[0].hari == 4
    assert suggestions[0].ruangan == "A101"

    # Uji ketahanan terhadap output JSON rusak (Stage 1 tidak boleh crash)
    broken_rescheduler = AIReschedulingService(
        db_session, llm_client=FakeLLMClient("Maaf saya tidak bisa membuat JSON")
    )
    assert broken_rescheduler.suggest_alternatives(jadwal_id=3) == []


def test_conflict_resolver_endpoints_admin_guard_satu_pintu_and_ics(
    client: TestClient, db_session: Session
) -> None:
    # 1. Tanpa header X-Role: admin_akademik -> 403 Forbidden
    assert client.get("/api/schedules/conflicts/3/suggestions").status_code == 403

    # 2. Dengan header Admin -> mendapat saran alternatif valid (<= 3)
    admin_headers = {"X-Role": "admin_akademik"}
    sugg_resp = client.get("/api/schedules/conflicts/3/suggestions", headers=admin_headers)
    assert sugg_resp.status_code == 200
    suggestions = sugg_resp.json()
    assert 1 <= len(suggestions) <= 3

    # 3. Prinsip Satu Pintu: Apply saran pertama via POST /conflicts/3/apply
    apply_resp = client.post(
        "/api/schedules/conflicts/3/apply",
        headers=admin_headers,
        json=suggestions[0],
    )
    assert apply_resp.status_code == 200
    assert apply_resp.json()["sequence"] == 1

    # 4. Admin Dashboard HTML tersedia
    ui_resp = client.get("/admin/conflict-resolver")
    assert ui_resp.status_code == 200
    assert "Admin Conflict Resolver Dashboard" in ui_resp.text

    # 5. Export iCalendar (.ics) valid dengan CRLF, UID stabil, SEQUENCE, dan RRULE UNTIL...Z
    ics_resp = client.get("/api/schedules/export.ics")
    assert ics_resp.status_code == 200
    assert "text/calendar" in ics_resp.headers["content-type"]
    raw_ics = ics_resp.text
    assert "\r\n" in raw_ics
    assert "BEGIN:VCALENDAR\r\n" in raw_ics
    assert "UID:jadwal-3@sevima-mini.local\r\n" in raw_ics
    assert "SEQUENCE:1\r\n" in raw_ics
    assert "RRULE:FREQ=WEEKLY;UNTIL=" in raw_ics
    assert "Z\r\n" in raw_ics

    # Verifikasi jadwal #3 di DB benar-benar sudah terupdate
    j3 = db_session.get(Jadwal, 3)
    assert j3 is not None and j3.sequence == 1
