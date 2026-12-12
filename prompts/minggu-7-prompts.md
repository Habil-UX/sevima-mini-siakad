# Kumpulan Prompt Engineering — Minggu 7 (Modul Jadwal & Ruangan: CSP & 3D Conflict Detection)

---

## Prompt 1 — Model 4 Entitas (`Ruangan`, `Dosen`, `Kelas`, `Jadwal`) & Migrasi Alembic
```text
Buat model SQLAlchemy 2.0 di app/models/jadwal.py:
- Ruangan: kode (String PK, mis. 'A101'), kapasitas (Integer > 0).
- Dosen: id (PK), nidn (unique), nama.
- Kelas: id (PK), kode_mk (FK matakuliah.kode_mk), nama_kelas, kuota (> 0), semester.
- Jadwal: id (PK), kelas_id (FK kelas.id), ruangan_kode (FK ruangan.kode), dosen_id (FK dosen.id),
  hari (Integer 1..6), jam_mulai (Time), jam_selesai (Time).
  Tambahkan CheckConstraint(jam_mulai < jam_selesai), CheckConstraint(hari 1..6),
  dan 2 composite index: (hari, ruangan_kode) serta (hari, dosen_id).
Tambahkan kolom nullable kelas_id (FK kelas.id) pada krs_detail dan buat migrasi Alembic dengan rollback.
```

---

## Prompt 2 — 3D Conflict Detector (Naive + Grouping/Sweep-Line)
```text
Buat app/services/conflict_detector.py dengan:
- Conflict frozen dataclass (type: Literal['room_conflict', 'lecturer_conflict'], affected: sorted tuple[int, int]).
- JadwalSlot frozen dataclass non-DB agar dapat diuji tanpa DB.
- Aturan half-open [jam_mulai, jam_selesai) dengan strict '<' (kelas back-to-back 08:00-09:40 & 09:40-11:20 tidak bentrok).
- Jangan laporkan 'time_overlap' sebagai konflik; laporkan keduanya jika ruangan DAN dosen sama.
- Versi 1: detect_conflicts_naive O(n^2) memakai itertools.combinations (ground-truth).
- Versi 2: detect_schedule_conflict O(n log n + k) memakai grouping (hari, ruangan) & (hari, dosen) + sort & sweep.
```

---

## Prompt 3 — SchedulingService (Pessimistic Lock, Capacity Check) & 4 REST Endpoints + Hypothesis
```text
Buat SchedulingService (app/services/scheduling_service.py) dan router /api/schedules (POST, PUT, DELETE, GET /conflicts):
- Urutan ketat _save_schedule: lock Ruangan -> Dosen (urutan tetap anti-deadlock), query bentrok SQL
  (kecualikan ID sendiri saat update), cek kapasitas max(kelas.kuota, enrolled_count) <= ruangan.kapasitas,
  session.add() paling akhir sebelum commit().
- Seed data menyertakan bentrok sengaja untuk demo GET /api/schedules/conflicts.
- Uji dengan pytest.mark.parametrize (5 kasus guard bug AI), API TestClient (409 conflict & capacity),
  serta 2 Hypothesis tests (Counter slot oracle & differential testing sweep == naive).
```
