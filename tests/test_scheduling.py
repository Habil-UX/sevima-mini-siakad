from collections import Counter
from datetime import time

import pytest
from fastapi.testclient import TestClient
from hypothesis import given, settings
from hypothesis import strategies as st
from sqlalchemy.orm import Session

from app.services.conflict_detector import (
    Conflict,
    JadwalSlot,
    detect_conflicts_naive,
    detect_schedule_conflict,
    make_conflict,
)
from app.services.scheduling_service import seed_default_jadwal_data


def j(
    jadwal_id: int,
    hari: int,
    mulai: str,
    selesai: str,
    ruangan: str,
    dosen_id: int,
) -> JadwalSlot:
    h1, m1 = (int(x) for x in mulai.split(":"))
    h2, m2 = (int(x) for x in selesai.split(":"))
    return JadwalSlot(
        id=jadwal_id,
        hari=hari,
        jam_mulai=time(h1, m1),
        jam_selesai=time(h2, m2),
        ruangan_kode=ruangan,
        dosen_id=dosen_id,
    )


BASE_SCHEDULE = j(1, hari=1, mulai="08:00", selesai="09:40", ruangan="A101", dosen_id=1)


@pytest.mark.parametrize(
    "other,expected",
    [
        # 1. Ruangan sama, dosen beda, overlap -> room_conflict
        (
            j(2, 1, "09:00", "10:40", "A101", 2),
            {make_conflict("room_conflict", 1, 2)},
        ),
        # 2. Dosen sama, ruangan beda, overlap -> lecturer_conflict
        (
            j(2, 1, "08:30", "10:00", "A102", 1),
            {make_conflict("lecturer_conflict", 1, 2)},
        ),
        # 3. Back-to-back tepat 09:40 -> tidak bentrok (guard bug <= vs <)
        (
            j(2, 1, "09:40", "11:20", "A101", 1),
            set(),
        ),
        # 4. Hari berbeda -> tidak bentrok (guard bug lupa cek hari)
        (
            j(2, 3, "08:00", "09:40", "A101", 1),
            set(),
        ),
        # 5. Nested di dalam jadwal 1, ruangan sama & dosen sama -> KEDUA konflik dilaporkan
        (
            j(2, 1, "08:20", "09:00", "A101", 1),
            {
                make_conflict("room_conflict", 1, 2),
                make_conflict("lecturer_conflict", 1, 2),
            },
        ),
        # 6. Jam overlap tapi ruangan beda & dosen beda -> BUKAN bentrok (no time_overlap!)
        (
            j(2, 1, "08:30", "09:30", "A102", 2),
            set(),
        ),
    ],
)
def test_conflict_detector_5_ai_bug_guards(
    other: JadwalSlot, expected: set[Conflict]
) -> None:
    schedules = [BASE_SCHEDULE, other]
    assert set(detect_conflicts_naive(schedules)) == expected
    assert set(detect_schedule_conflict(schedules)) == expected


def test_api_conflicts_create_update_delete_and_capacity(
    client: TestClient, db_session: Session
) -> None:
    # 1. GET /conflicts mendeteksi bentrok sengaja dari seed data
    seeded_conflicts = client.get("/api/schedules/conflicts")
    assert seeded_conflicts.status_code == 200
    body = seeded_conflicts.json()
    assert body["total_conflicts"] >= 2
    types = {c["type"] for c in body["conflicts"]}
    assert "room_conflict" in types
    assert "lecturer_conflict" in types

    # 2. POST jadwal valid (Selasa 08:00-09:40, A101 cap 40, kelas 1 kuota 40 -> tepat 40/40 diizinkan)
    created = client.post(
        "/api/schedules",
        json={
            "kelas_id": 1,
            "ruangan_kode": "A101",
            "dosen_id": 1,
            "hari": 2,
            "jam_mulai": "08:00:00",
            "jam_selesai": "09:40:00",
        },
    )
    assert created.status_code == 201
    jadwal_id = created.json()["id"]

    # 3. POST jadwal bentrok ruangan -> 409 Conflict dengan 'room_conflict' di body
    conflict_resp = client.post(
        "/api/schedules",
        json={
            "kelas_id": 2,
            "ruangan_kode": "A101",
            "dosen_id": 2,
            "hari": 2,
            "jam_mulai": "09:00:00",
            "jam_selesai": "10:40:00",
        },
    )
    assert conflict_resp.status_code == 409
    assert any(c["type"] == "room_conflict" for c in conflict_resp.json()["conflicts"])

    # 4. POST kapasitas tidak cukup (Kelas 4 kuota 35 di A102 kapasitas 30 -> 409)
    cap_resp = client.post(
        "/api/schedules",
        json={
            "kelas_id": 4,
            "ruangan_kode": "A102",
            "dosen_id": 2,
            "hari": 4,
            "jam_mulai": "08:00:00",
            "jam_selesai": "09:40:00",
        },
    )
    assert cap_resp.status_code == 409
    assert "A102" in cap_resp.json()["detail"]
    assert "30" in cap_resp.json()["detail"]
    assert "35" in cap_resp.json()["detail"]

    # 5. PUT geser jadwal sendiri 15 menit (08:15-09:55) -> TIDAK bentrok dengan diri sendiri
    updated = client.put(
        f"/api/schedules/{jadwal_id}",
        json={
            "kelas_id": 1,
            "ruangan_kode": "A101",
            "dosen_id": 1,
            "hari": 2,
            "jam_mulai": "08:15:00",
            "jam_selesai": "09:55:00",
        },
    )
    assert updated.status_code == 200
    assert updated.json()["jam_mulai"] == "08:15:00"

    # 6. Format jam tidak valid (jam_selesai <= jam_mulai) -> 400
    bad_time = client.post(
        "/api/schedules",
        json={
            "kelas_id": 1,
            "ruangan_kode": "A101",
            "dosen_id": 1,
            "hari": 5,
            "jam_mulai": "10:00:00",
            "jam_selesai": "09:00:00",
        },
    )
    assert bad_time.status_code == 400

    # 7. DELETE jadwal + 404 jika dihapus ulang / resource tidak ada
    assert client.delete(f"/api/schedules/{jadwal_id}").status_code == 200
    assert client.delete(f"/api/schedules/{jadwal_id}").status_code == 404
    assert client.put("/api/schedules/9999", json={
        "kelas_id": 1, "ruangan_kode": "A101", "dosen_id": 1,
        "hari": 5, "jam_mulai": "08:00:00", "jam_selesai": "09:40:00",
    }).status_code == 404

    # Idempotent seeder check
    assert seed_default_jadwal_data(db_session) == {
        "ruangan": 0, "dosen": 0, "kelas": 0, "jadwal": 0
    }


schedule_tuple_strategy = st.tuples(
    st.integers(min_value=1, max_value=3),   # Hari 1-3 (ruang sempit agar bentrok sering)
    st.integers(min_value=7, max_value=16),  # Jam mulai 07:00 - 16:00
    st.integers(min_value=1, max_value=3),   # Durasi 1 - 3 jam
    st.sampled_from(["A101", "A102"]),       # 2 ruangan
    st.integers(min_value=1, max_value=3),   # 3 dosen
)


@settings(max_examples=200, deadline=None)
@given(raw_items=st.lists(schedule_tuple_strategy, max_size=25))
def test_property_no_conflict_invariant_with_slot_counter_oracle(
    raw_items: list[tuple[int, int, int, str, int]]
) -> None:
    """
    Property 1 (Independent Counter Oracle):
    Simulasi admin menambah jadwal satu per satu jika detector tidak menemukan konflik.
    Oracle independen memecah setiap jadwal diterima ke slot 1-jam per ruangan dan per dosen,
    lalu memastikan tidak ada slot yang terpakai > 1 kali.
    """
    accepted: list[JadwalSlot] = []
    for idx, (hari, start_h, dur_h, room, dosen_id) in enumerate(raw_items, start=1):
        cand = JadwalSlot(
            id=idx,
            hari=hari,
            jam_mulai=time(start_h, 0),
            jam_selesai=time(start_h + dur_h, 0),
            ruangan_kode=room,
            dosen_id=dosen_id,
        )
        if not detect_schedule_conflict(accepted + [cand]):
            accepted.append(cand)

    room_slots: Counter[tuple[int, str, int]] = Counter()
    lecturer_slots: Counter[tuple[int, int, int]] = Counter()
    for s in accepted:
        for h in range(s.jam_mulai.hour, s.jam_selesai.hour):
            room_slots[(s.hari, s.ruangan_kode, h)] += 1
            lecturer_slots[(s.hari, s.dosen_id, h)] += 1

    assert all(count <= 1 for count in room_slots.values())
    assert all(count <= 1 for count in lecturer_slots.values())


@settings(max_examples=200, deadline=None)
@given(raw_items=st.lists(schedule_tuple_strategy, max_size=30))
def test_property_differential_sweep_equals_naive(
    raw_items: list[tuple[int, int, int, str, int]]
) -> None:
    """
    Property 2 (Differential Testing):
    Sweep-line O(n log n + k) HARUS menghasilkan himpunan DAN jumlah konflik (Counter)
    yang persis sama dengan implementasi naive O(n^2).
    """
    schedules = [
        JadwalSlot(
            id=idx,
            hari=hari,
            jam_mulai=time(start_h, 0),
            jam_selesai=time(start_h + dur_h, 0),
            ruangan_kode=room,
            dosen_id=dosen_id,
        )
        for idx, (hari, start_h, dur_h, room, dosen_id) in enumerate(raw_items, start=1)
    ]
    assert Counter(detect_schedule_conflict(schedules)) == Counter(
        detect_conflicts_naive(schedules)
    )
