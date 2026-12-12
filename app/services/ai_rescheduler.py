import json
from datetime import time
from typing import Protocol

from pydantic import BaseModel, Field, ValidationError, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.jadwal import Jadwal, Kelas, Ruangan
from app.models.krs import KRSDetail
from app.services.conflict_detector import JadwalSlot, detect_schedule_conflict
from app.services.scheduling_exceptions import ScheduleNotFoundError

# Slot waktu standar kuliah (pagi/siang diprioritaskan)
STANDARD_TIME_SLOTS: list[tuple[time, time]] = [
    (time(8, 0), time(9, 40)),
    (time(9, 40), time(11, 20)),
    (time(13, 0), time(14, 40)),
    (time(14, 40), time(16, 20)),
]


class RescheduleSuggestion(BaseModel):
    hari: int = Field(..., ge=1, le=6)
    jam_mulai: time
    jam_selesai: time
    ruangan: str = Field(..., min_length=1, max_length=20)
    reason: str = Field(..., min_length=3, max_length=300)

    @model_validator(mode="after")
    def validate_time_order(self) -> "RescheduleSuggestion":
        if self.jam_mulai >= self.jam_selesai:
            raise ValueError("jam_mulai harus < jam_selesai")
        return self


class LLMClient(Protocol):
    def complete(self, prompt: str) -> str: ...


class DefaultSchedulingLLMClient:
    """
    Fallback LLM client lokal deterministik saat API key eksternal tidak diset.
    Memilih 3 slot terbaik (prioritas pagi/siang) dari daftar available_slots dalam JSON.
    """

    def complete(self, prompt: str) -> str:
        marker = "AVAILABLE_SLOTS_JSON:"
        if marker not in prompt:
            return "[]"
        raw_json = prompt.split(marker, 1)[1].strip()
        try:
            slots = json.loads(raw_json)
        except json.JSONDecodeError:
            return "[]"
        top3 = slots[:3]
        suggestions = [
            {
                "hari": s["hari"],
                "jam_mulai": s["jam_mulai"],
                "jam_selesai": s["jam_selesai"],
                "ruangan": s["ruangan"],
                "reason": (
                    f"Slot pagi/siang bebas bentrok di ruang {s['ruangan']} "
                    f"(kapasitas {s['kapasitas']} kursi)"
                ),
            }
            for s in top3
        ]
        return json.dumps(suggestions)


def compute_available_slots(db: Session, jadwal: Jadwal) -> list[dict]:
    """
    Menghitung slot bebas secara deterministik oleh kode kita sendiri (AI tidak pernah
    boleh mengarang slot), menggunakan detect_schedule_conflict dari Minggu 7.
    """
    kelas = db.get(Kelas, jadwal.kelas_id)
    enrolled = db.execute(
        select(func.count(KRSDetail.id)).where(KRSDetail.kelas_id == jadwal.kelas_id)
    ).scalar_one()
    required_seats = max(kelas.kuota if kelas else 0, enrolled)

    rooms = db.execute(
        select(Ruangan).where(Ruangan.kapasitas >= required_seats).order_by(Ruangan.kapasitas.asc())
    ).scalars().all()
    other_schedules = db.execute(
        select(Jadwal).where(Jadwal.id != jadwal.id)
    ).scalars().all()

    available: list[dict] = []
    for hari in range(1, 6):  # Prioritas Senin-Jumat
        for jam_mulai, jam_selesai in STANDARD_TIME_SLOTS:
            for room in rooms:
                candidate = JadwalSlot(
                    id=-1,
                    hari=hari,
                    jam_mulai=jam_mulai,
                    jam_selesai=jam_selesai,
                    ruangan_kode=room.kode,
                    dosen_id=jadwal.dosen_id,
                )
                conflicts = detect_schedule_conflict(list(other_schedules) + [candidate])
                if not any(-1 in c.affected for c in conflicts):
                    available.append(
                        {
                            "hari": hari,
                            "jam_mulai": jam_mulai.strftime("%H:%M:%S"),
                            "jam_selesai": jam_selesai.strftime("%H:%M:%S"),
                            "ruangan": room.kode,
                            "kapasitas": room.kapasitas,
                        }
                    )
                    if len(available) >= 12:
                        return available
    return available


class AIReschedulingService:
    """
    AI suggests, our validator decides.
    Menerapkan 4-Stage Validation Filter pada seluruh keluaran LLMClient:
    1. JSON Parsing (ekstrak substring [...] secara aman)
    2. Schema Validation (Pydantic RescheduleSuggestion)
    3. Room & Capacity Check (DB lookup + kapasitas >= required_seats)
    4. Conflict Check (detect_schedule_conflict dengan candidate id = -1)
    """

    def __init__(
        self, db: Session, llm_client: LLMClient | None = None
    ) -> None:
        self.db = db
        self.llm_client: LLMClient = llm_client or DefaultSchedulingLLMClient()

    @staticmethod
    def _parse_json_array(raw_output: str) -> list[dict]:
        start = raw_output.find("[")
        end = raw_output.rfind("]")
        if start == -1 or end == -1 or end < start:
            return []
        try:
            parsed = json.loads(raw_output[start : end + 1])
            return parsed if isinstance(parsed, list) else []
        except json.JSONDecodeError:
            return []

    def suggest_alternatives(self, jadwal_id: int) -> list[RescheduleSuggestion]:
        jadwal = self.db.get(Jadwal, jadwal_id)
        if jadwal is None:
            raise ScheduleNotFoundError(f"Jadwal dengan id {jadwal_id} tidak ditemukan")

        kelas = self.db.get(Kelas, jadwal.kelas_id)
        enrolled = self.db.execute(
            select(func.count(KRSDetail.id)).where(KRSDetail.kelas_id == jadwal.kelas_id)
        ).scalar_one()
        required_seats = max(kelas.kuota if kelas else 0, enrolled)

        available_slots = compute_available_slots(self.db, jadwal)
        prompt = (
            "Anda adalah scheduling assistant. Pilih 3 alternatif jadwal terbaik "
            "(prioritas pagi/siang, minimal disruption) dalam format JSON array "
            "[{hari, jam_mulai, jam_selesai, ruangan, reason}].\n"
            f"Jadwal bentrok: id={jadwal.id}, kelas_id={jadwal.kelas_id}, "
            f"hari={jadwal.hari}, jam={jadwal.jam_mulai}-{jadwal.jam_selesai}, "
            f"ruangan={jadwal.ruangan_kode}, dosen_id={jadwal.dosen_id}, kursi={required_seats}.\n"
            f"AVAILABLE_SLOTS_JSON:{json.dumps(available_slots)}"
        )

        raw_response = self.llm_client.complete(prompt)

        # Stage 1: Safe JSON parsing
        raw_items = self._parse_json_array(raw_response)

        other_schedules = self.db.execute(
            select(Jadwal).where(Jadwal.id != jadwal.id)
        ).scalars().all()

        validated: list[RescheduleSuggestion] = []
        for item in raw_items:
            if not isinstance(item, dict):
                continue

            # Stage 2: Pydantic Schema validation
            try:
                suggestion = RescheduleSuggestion.model_validate(item)
            except ValidationError:
                continue

            # Stage 3: Room existence & capacity check
            room = self.db.get(Ruangan, suggestion.ruangan)
            if room is None or room.kapasitas < required_seats:
                continue

            # Stage 4: Conflict detection with candidate id = -1
            candidate = JadwalSlot(
                id=-1,
                hari=suggestion.hari,
                jam_mulai=suggestion.jam_mulai,
                jam_selesai=suggestion.jam_selesai,
                ruangan_kode=suggestion.ruangan,
                dosen_id=jadwal.dosen_id,
            )
            conflicts = detect_schedule_conflict(list(other_schedules) + [candidate])
            if any(-1 in c.affected for c in conflicts):
                continue

            validated.append(suggestion)
            if len(validated) == 3:
                break

        return validated
