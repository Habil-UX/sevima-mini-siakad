# Kumpulan Prompt Engineering — Minggu 5 (Modul KRS: Fondasi & Aturan)

Dokumen ini mencatat rangkaian prompt yang digunakan pada Minggu 5 untuk membangun skema database KRS, Chain of Responsibility validators, query SQL prasyarat teroptimasi, dan `KRSManager`.

---

## Prompt 1 — Skema Database KRS 4 Tabel + `skala_nilai` & Migrasi Alembic
```text
Desain model SQLAlchemy 2.0 dan migrasi Alembic untuk modul KRS (terhubung ke calon_mahasiswa.nim dari modul PMB):
- matakuliah: kode_mk (PK), nama, sks (CHECK 1..4), hari (CHECK 1..6), jam_mulai, jam_selesai (CHECK jam_mulai < jam_selesai),
  serta self-referencing relationship prasyarat dengan primaryjoin & secondaryjoin eksplisit.
- prerequisite: association Table dengan composite PK (kode_mk, kode_prasyarat).
- krs: id (PK), nim (FK calon_mahasiswa.nim), semester (String(5), contoh "20251"),
  status (Enum KRSStatus: DRAFT, SUBMITTED, APPROVED, REVISION), dosen_pa_id, UniqueConstraint(nim, semester).
- krs_detail: id (PK), krs_id (FK krs.id), kode_mk (FK matakuliah.kode_mk), nilai (nullable), UniqueConstraint(krs_id, kode_mk).
- skala_nilai: huruf (PK), bobot (Float, C = 2.0).
```

---

## Prompt 2 — Chain of Responsibility Validators & Query Prasyarat `NOT EXISTS`
```text
Implementasikan Chain of Responsibility pattern di app/services/krs_validators.py:
- ValidationResult(ok: bool, message: str) frozen dataclass, KRSContext, Validator(ABC) dengan set_next & validate (fail-fast), build_chain.
- 4 Concrete Validators:
  1. DuplicateValidator (cegah double enrollment)
  2. SKSValidator (MAX_SKS = 24; tepat 24 SKS diperbolehkan; pesan menyertakan total SKS)
  3. PrerequisiteValidator (gunakan query SQL NOT EXISTS join skala_nilai bobot >= 2.0 dan k.semester < :semester;
     hindari perbandingan string nilai >= 'C'; tampilkan nama MK prasyarat yang belum terpenuhi)
  4. ConflictValidator (rumus interval intersection strict < agar kelas back-to-back tidak dianggap bentrok)
```

---

## Prompt 3 — KRSManager Service (Row Lock, Single Transaction) & Thin FastAPI Router
```text
Implementasikan KRSManager (app/services/krs_manager.py) dengan Dependency Injection daftar Validator:
- add_course(nim, semester, kode_mk): lock baris krs dengan with_for_update(), status guard DRAFT/REVISION,
  jalankan fail-fast chain, insert krs_detail, commit tunggal, tangani IntegrityError.
- remove_course(nim, semester, kode_mk): lock baris krs, status guard DRAFT/REVISION, hapus detail, commit.
- validate_krs(nim, semester): jalankan collect-all seluruh validator pada semua MK di KRS.
Tambahkan thin FastAPI endpoints di app/routers/krs.py (/api/krs/courses, /{nim}/{semester}, /{nim}/{semester}/validate)
beserta unit test pytest dan pembuktian EXPLAIN QUERY PLAN sebelum vs sesudah composite index.
```
