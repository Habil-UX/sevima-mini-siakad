from datetime import time

from hypothesis import given, settings
from hypothesis import strategies as st

from app.models.krs import Matakuliah
from app.services.krs_validators import (
    ConflictValidator,
    KRSContext,
    MAX_SKS,
    SKSValidator,
)


def _make_mk(
    idx: int,
    sks: int = 3,
    hari: int = 1,
    start_hour: int = 8,
    duration_hours: int = 2,
) -> Matakuliah:
    return Matakuliah(
        kode_mk=f"MK{idx:03d}",
        nama=f"Matakuliah {idx}",
        sks=sks,
        hari=hari,
        jam_mulai=time(start_hour, 0),
        jam_selesai=time(start_hour + duration_hours, 0),
    )


@settings(max_examples=1000, deadline=None)
@given(sks_list=st.lists(st.integers(min_value=1, max_value=4), max_size=40))
def test_property_total_sks_never_exceeds_24(sks_list: list[int]) -> None:
    """
    Property-Based Test 1 (1.000 kombinasi acak, in-memory tanpa DB):
    - Safety: Total SKS yang diterima SKSValidator tidak pernah melebihi 24.
    - Soundness (Non-triviality): Setiap penolakan hanya terjadi bila current_total + sks > 24.
    """
    validator = SKSValidator(max_sks=MAX_SKS)
    accepted: list[Matakuliah] = []

    for idx, sks in enumerate(sks_list):
        target = _make_mk(idx=idx, sks=sks)
        current_total = sum(mk.sks for mk in accepted)
        ctx = KRSContext(
            nim="2026001-0001",
            semester="20252",
            existing_courses=accepted,
            target_course=target,
            session=None,  # type: ignore[arg-type]
        )
        result = validator.check(ctx)
        if result.ok:
            accepted.append(target)
        else:
            # Soundness assertion: tidak boleh menolak jika sebenarnya masih <= 24
            assert current_total + sks > MAX_SKS

        # Safety invariant: tidak pernah melampaui 24 SKS di setiap langkah
        assert sum(mk.sks for mk in accepted) <= MAX_SKS


def _course_slots_oracle(mk: Matakuliah) -> set[tuple[int, int]]:
    """
    Independent Oracle (TIDAK memakai ulang ConflictValidator._is_overlapping):
    Mengubah rentang jam kuliah menjadi himpunan slot 30 menit terpisah.
    """
    start_slot = mk.jam_mulai.hour * 2 + (mk.jam_mulai.minute // 30)
    end_slot = mk.jam_selesai.hour * 2 + (mk.jam_selesai.minute // 30)
    return {(mk.hari, slot) for slot in range(start_slot, end_slot)}


schedule_item_strategy = st.tuples(
    st.integers(min_value=1, max_value=3),  # Batasi 3 hari (Sen-Rab) agar bentrok sering terjadi
    st.integers(min_value=8, max_value=16),  # Jam mulai 08:00 - 16:00
    st.integers(min_value=1, max_value=3),  # Durasi 1 - 3 jam
)


@settings(max_examples=300, deadline=None)
@given(schedules=st.lists(schedule_item_strategy, max_size=25))
def test_property_accepted_schedules_never_conflict(
    schedules: list[tuple[int, int, int]]
) -> None:
    """
    Property-Based Test 2 (Independent Slot-Set Oracle):
    Seluruh mata kuliah yang lolos ConflictValidator dijamin memiliki irisan slot waktu kosong.
    """
    validator = ConflictValidator()
    accepted: list[Matakuliah] = []

    for idx, (hari, start_h, dur_h) in enumerate(schedules):
        target = _make_mk(idx=idx, hari=hari, start_hour=start_h, duration_hours=dur_h)
        ctx = KRSContext(
            nim="2026001-0001",
            semester="20252",
            existing_courses=accepted,
            target_course=target,
            session=None,  # type: ignore[arg-type]
        )
        if validator.check(ctx).ok:
            accepted.append(target)

    # Independent oracle check: total slot semua MK == ukuran union seluruh slot
    all_slot_sets = [_course_slots_oracle(mk) for mk in accepted]
    total_individual_slots = sum(len(s) for s in all_slot_sets)
    union_slots = set().union(*all_slot_sets) if all_slot_sets else set()
    assert total_individual_slots == len(union_slots)
