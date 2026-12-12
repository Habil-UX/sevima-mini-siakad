# Kumpulan Prompt Engineering — Minggu 3 (Implementasi Modul PMB)

Dokumen ini mencatat rangkaian prompt yang digunakan untuk mengimplementasikan modul **Penerimaan Mahasiswa Baru (PMB)** berbasis FastAPI, SQLAlchemy, Alembic, NIM Generator *thread-safe*, dan `pytest`.

---

## Prompt 1 — Skema Database SQLAlchemy & Migrasi Alembic
> **Tujuan**: Mentranslasikan Class Diagram PMB menjadi model SQLAlchemy dengan constraint ketat serta skrip migrasi Alembic yang mendukung rollback.

```text
Desain skema database PMB untuk sistem akademik SEVIMA-Mini menggunakan SQLAlchemy 2.0 dan Alembic:
- Tabel program_studi: id (PK), kode (String(3), unique, not null), nama, fakultas.
- Tabel calon_mahasiswa: id (PK), nama_lengkap, email (unique, index), phone, tanggal_lahir,
  alamat, program_studi_id (FK program_studi.id), jalur_masuk (Enum: SNBP/SNBT/Mandiri),
  status (Enum: pending/approved/rejected, default pending), nim (String(12), unique, nullable),
  created_at (UTC), approved_at (nullable).
Tambahkan validasi format email dan nomor telepon Indonesia (^(\+62|62|0)8[1-9][0-9]{6,10}$)
pada Pydantic schema dan model SQLAlchemy, serta konfigurasi Alembic upgrade() dan downgrade().
```

---

## Prompt 2 — Generator NIM Thread-Safe & Idempotent
> **Tujuan**: Menghasilkan NIM berformat `[Tahun:4][Kode Prodi:3]-[Running Number:4]` yang aman dari *race condition* dan idempotent.

```text
Implementasikan fungsi generate_nim(tahun: int, kode_prodi: str, db: Session) -> str
dan assign_nim_with_retry() di app/services/nim_generator.py:
- Format NIM: [Tahun:4][Kode Prodi:3]-[Running Number:4] (contoh: 2026001-0001).
- Thread-safe / anti race condition: gunakan SELECT ... FOR UPDATE pada DB row-level locking,
  fallback BEGIN IMMEDIATE pada SQLite, threading.Lock in-process, serta retry pada IntegrityError.
- Sequential: ambil nomor urut terakhir berdasarkan prefix tahun+kode_prodi lalu increment +1 (zero-pad 4 digit).
- Idempotent: jika pendaftar sudah berstatus approved dan sudah punya NIM, kembalikan NIM lama tanpa increment.
```

---

## Prompt 3 — FastAPI REST Endpoints & Error Handling
> **Tujuan**: Membangun endpoint `/api/pmb` berbasis Dependency Injection (`get_db`, `PMBService`) dengan status HTTP akurat (`201`, `200`, `400`, `404`, `409`).

```text
Buat FastAPI router /api/pmb dengan Dependency Injection (db: Session = Depends(get_db)):
1. POST /api/pmb/register (201 Created): validasi input (400 Bad Request untuk format phone/email/jalur salah),
   cek duplikasi email (409 Conflict), cek program_studi_id (404 Not Found), simpan status 'pending'.
2. GET /api/pmb/status/{id} (200 OK / 404 Not Found): detail pendaftar, status, dan NIM.
3. PUT /api/pmb/approve/{id} (200 OK / 400 / 404): tolak jika status 'rejected' (400),
   idempotent jika sudah 'approved', generate NIM & isi approved_at jika 'pending'.
4. GET /api/pmb/stats (200 OK): statistik total pendaftar, per status, per jalur_masuk, dan per program_studi.
Tambahkan custom RequestValidationError handler agar mengembalikan 400 Bad Request, serta auto-seed 3 program studi default saat startup.
```

---

## Prompt 4 — Unit Testing Pytest & Coverage >= 80%
> **Tujuan**: Memverifikasi seluruh skenario fungsional dan *edge cases* menggunakan database SQLite in-memory yang terisolasi.

```text
Buat unit test pytest di tests/conftest.py dan tests/test_pmb.py dengan fixture database SQLite
in-memory terisolasi (override dependency get_db) mencakup minimal:
- test_register_success (201)
- test_register_duplicate_email (409)
- test_invalid_phone_format (400)
- test_invalid_email_format (400)
- test_approve_generate_nim (format sequential -0001, -0002)
- test_approve_idempotent (approve 2x menghasilkan NIM sama)
- test_approve_invalid_data (404 not found & 400 status rejected)
- test_get_status_and_stats (status & dashboard stats)
Target coverage >= 80% dengan pytest --cov=app --cov-report=term-missing.
```

