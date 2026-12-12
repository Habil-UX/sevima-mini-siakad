import itertools
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import time
from typing import Literal, Protocol

ConflictType = Literal["room_conflict", "lecturer_conflict"]


class ScheduleLike(Protocol):
    id: int
    hari: int
    jam_mulai: time
    jam_selesai: time
    ruangan_kode: str
    dosen_id: int


@dataclass(frozen=True)
class JadwalSlot:
    """Objek ringan non-DB dengan nama atribut identik dengan ORM Jadwal."""

    id: int
    hari: int
    jam_mulai: time
    jam_selesai: time
    ruangan_kode: str
    dosen_id: int


@dataclass(frozen=True)
class Conflict:
    """Frozen dataclass (hashable untuk set/Counter di pengujian) dengan pasangan ID terurut."""

    type: ConflictType
    affected: tuple[int, int]


def make_conflict(conflict_type: ConflictType, id_a: int, id_b: int) -> Conflict:
    pair = (id_a, id_b) if id_a <= id_b else (id_b, id_a)
    return Conflict(type=conflict_type, affected=pair)


def intervals_overlap(a: ScheduleLike, b: ScheduleLike) -> bool:
    """
    Aturan interval half-open [jam_mulai, jam_selesai):
    Bentrok jika hari sama DAN a.jam_mulai < b.jam_selesai DAN b.jam_mulai < a.jam_selesai.
    Kelas back-to-back (mis. 08:00-09:40 dan 09:40-11:20) TIDAK bentrok.
    """
    return (
        a.hari == b.hari
        and a.jam_mulai < b.jam_selesai
        and b.jam_mulai < a.jam_selesai
    )


def detect_conflicts_naive(schedules: Iterable[ScheduleLike]) -> list[Conflict]:
    """
    Versi 1 — Naive O(n^2) memakai itertools.combinations.
    Dipertahankan permanen sebagai ground-truth untuk differential testing.
    Hanya melaporkan 'room_conflict' dan 'lecturer_conflict' (BUKAN 'time_overlap').
    """
    conflicts: list[Conflict] = []
    for a, b in itertools.combinations(schedules, 2):
        if not intervals_overlap(a, b):
            continue
        if a.ruangan_kode == b.ruangan_kode:
            conflicts.append(make_conflict("room_conflict", a.id, b.id))
        if a.dosen_id == b.dosen_id:
            conflicts.append(make_conflict("lecturer_conflict", a.id, b.id))
    return conflicts


def _sweep_dimension(
    schedules: list[ScheduleLike],
    key_fn: Callable[[ScheduleLike], tuple],
    conflict_type: ConflictType,
) -> list[Conflict]:
    grouped: dict[tuple, list[ScheduleLike]] = defaultdict(list)
    for item in schedules:
        grouped[key_fn(item)].append(item)

    found: list[Conflict] = []
    for group in grouped.values():
        if len(group) < 2:
            continue
        group.sort(key=lambda s: (s.jam_mulai, s.jam_selesai, s.id))
        active: list[ScheduleLike] = []
        for current in group:
            # Strict '>' sesuai interval half-open [jam_mulai, jam_selesai)
            active = [a for a in active if a.jam_selesai > current.jam_mulai]
            for prev in active:
                found.append(make_conflict(conflict_type, prev.id, current.id))
            active.append(current)
    return found


def detect_schedule_conflict(schedules: Iterable[ScheduleLike]) -> list[Conflict]:
    """
    Versi 2 — Optimized Grouping + Sort & Sweep O(n log n + k).
    Mengelompokkan berdasarkan (hari, ruangan_kode) dan (hari, dosen_id),
    mengurutkan berdasarkan jam_mulai, lalu melakukan sweep aktif.
    """
    items = list(schedules)
    room_conflicts = _sweep_dimension(
        items, key_fn=lambda s: (s.hari, s.ruangan_kode), conflict_type="room_conflict"
    )
    lecturer_conflicts = _sweep_dimension(
        items, key_fn=lambda s: (s.hari, s.dosen_id), conflict_type="lecturer_conflict"
    )
    return room_conflicts + lecturer_conflicts
