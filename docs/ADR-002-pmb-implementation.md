# Architecture Decision Record (ADR-002): Keputusan Implementasi Modul PMB (Minggu 3 & 4)

**Status**: Accepted (Updated Week 4) | **Lingkup**: Backend FastAPI, Skema 4 Tabel (`nim_counter`), State Machine, Validasi HTTP 400 vs 422, NIM Generator

---

## 1. Konteks
Pada fase implementasi **Minggu 3–4 (Modul PMB)**, desain UML Minggu 1–2 diterjemahkan ke backend FastAPI + SQLAlchemy 2.x + Alembic. Terdapat lima keputusan arsitektur penting: (1) skema relasional 3 tabel domain + tabel `nim_counter`, (2) format NIM dengan tanda hubung, (3) strategi *race condition handling* berbasis database lock vs Python lock, (4) pemetaan status HTTP state machine (`200` idempotent, `409` konflik state, `400` validasi input), dan (5) batasan pengujian SQLite vs MySQL.

## 2. Keputusan Arsitektur
1. **Skema Relasional (`program_studi`, `jalur_masuk`, `calon_mahasiswa`, `nim_counter`)**:
   - `jalur_masuk` dipisahkan sebagai tabel referensi dengan FK `calon_mahasiswa.jalur_masuk_id` (`PRAGMA foreign_keys=ON` di SQLite) dan `create_constraint=True` pada `Enum(StatusPendaftaran)`.
   - `nim_counter` menyimpan composite PK `(tahun, kode_prodi)` dan `last_number` agar setiap kombinasi tahun & prodi memiliki counter terisolasi yang reset mulai `0001`.
2. **Keputusan Format NIM (Dengan Tanda Hubung — 12 Karakter)**:
   - Dipilih format `[Tahun:4][Kode Prodi:3]-[Running Number:4]` (contoh: `2026001-0001`) agar mudah dibaca manusia (*human-readable*) dan konsisten dengan contoh pada dokumen tugas, dengan batas maksimum `9999` dan zero-padding 4 digit.
3. **Database Row Lock (`SELECT ... FOR UPDATE`) + Satu Transaksi Atomik**:
   - **Mengapa bukan `threading.Lock` Python?** Server produksi berjalan di multi-worker/multi-process sehingga lock di memori Python tidak melindungi antar-proses.
   - `generate_nim()` mengunci baris `nim_counter` di database menggunakan `with_for_update()` dan hanya memanggil `db.flush()` (bukan `db.commit()`). `PMBService.approve()` melakukan satu `db.commit()` di akhir agar seluruh operasi (lock pendaftar, increment counter, set status & NIM) bersifat atomik; `IntegrityError` ditangani dengan `rollback()` + retry (maks 3x) sebagai safety net.
4. **State Machine & Kontrak HTTP Status**:
   - `PUT /api/pmb/approve/{id}` & `PUT /api/pmb/reject/{id}`: re-approve/re-reject mengembalikan `200 OK` (*idempotent*, tanpa menaikkan `nim_counter`); melanggar *terminal state* (approve `rejected` atau reject `approved`) mengembalikan `409 Conflict`.
   - Error validasi Pydantic dikembalikan sebagai `400 Bad Request` (menggantikan default `422` FastAPI via custom `RequestValidationError` handler) agar selaras dengan spesifikasi test.

## 3. Konsekuensi, Trade-off & Keterbatasan
- **Positif**: Desain tahan terhadap *concurrent approval* pada RDBMS produksi (MySQL InnoDB / PostgreSQL), 20 unit test lulus dalam 2.47s dengan **89.92% coverage**, dan dokumentasi Swagger UI (`/docs`) lengkap dengan kode respons error.
- **Keterbatasan (Jujur untuk Viva & PR)**: Pengujian otomatis memakai SQLite in-memory (`StaticPool`) yang mengabaikan `FOR UPDATE`; verifikasi *row-level locking* nyata perlu dilakukan secara manual pada MySQL InnoDB sebelum masuk produksi.
