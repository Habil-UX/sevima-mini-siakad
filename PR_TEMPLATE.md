# Pull Request Template — SEVIMA-Mini (AI-First Development)

## 1. Feature / Issue Resolved
- **Modul / Minggu:** <!-- Contoh: Minggu 3–4 — Modul PMB (Approve, Reject, NIM Generator, Pytest) -->
- **Ringkasan Perubahan:**
  - [ ] Model & Migrasi Alembic (`program_studi`, `jalur_masuk`, `calon_mahasiswa`, `nim_counter`)
  - [ ] REST API Endpoints (`/api/pmb/register`, `/status/{id}`, `/approve/{id}`, `/reject/{id}`, `/stats`)
  - [ ] NIM Generator berbasis database row-lock (`SELECT ... FOR UPDATE` + `db.flush()`)
  - [ ] Unit & Integration Tests (`pytest --cov=app --cov-fail-under=80`)

## 2. What AI Assisted With
- Merancang draf awal model SQLAlchemy, skema Pydantic, migrasi Alembic, layanan `PMBService`, dan suite `pytest`.
- **Revisi Manual yang Dilakukan (Wajib Dijelaskan):**
  - Mengganti `threading.Lock` Python hasil draf AI dengan tabel `nim_counter` + `SELECT ... FOR UPDATE` di database agar aman untuk multi-worker/multi-process.
  - Memastikan `generate_nim()` hanya memanggil `db.flush()` (bukan `db.commit()`) sehingga alur `approve()` berjalan dalam satu transaksi atomik.
  - Menambahkan state machine terminal (`409 Conflict` saat approve pendaftar `rejected` atau reject pendaftar `approved`).

## 3. Top 3 Best Prompts Used
1. **Database Schema & Alembic:** Desain 3 tabel relasional + `nim_counter` dengan `create_constraint=True` dan rollback FK-safe.
2. **DB-Locked NIM Generator:** Implementasi `generate_nim()` dengan `NimCounter`, `SELECT ... FOR UPDATE`, `db.flush()`, dan retry `IntegrityError`.
3. **Pytest AAA & Idempotency:** Pengujian `test_approve_idempotent` yang memverifikasi pendaftar berikutnya mendapat `-0002` (bukan `-0003`) serta reset urutan per prodi.

## 4. Risks & Limitations (Honest Assessment)
- Pengujian otomatis saat ini menggunakan **SQLite in-memory (`StaticPool`)**, yang mengabaikan `FOR UPDATE` dan tidak menguji *row-level locking* secara nyata seperti pada MySQL InnoDB/PostgreSQL.
- Parameter `dosen_pa_id` pada `POST /api/krs/{nim}/{semester}/approve` dan `/revise` sementara dikirim melalui request body karena modul autentikasi/JWT belum diimplementasikan (idealnya diambil dari identitas user terautentikasi).
- Query deteksi bentrok jadwal pada `SchedulingService` saat ini belum memfilter `semester` aktif (akan disinkronkan bersama integrasi penuh KRS & Observer Pattern di Minggu 8).
- `PresensiPort` pada `GradeService` masih menggunakan `DictPresensiStub` (akan ditukar dengan implementasi modul Presensi QR pada Minggu 12 tanpa mengubah kode `GradeService`).
- *Load testing* untuk skenario *concurrent approval* skala produksi (ratusan request simultan) belum dijalankan pada server MySQL terpisah dan perlu diverifikasi manual sebelum deployment produksi.

## 5. How to Test
```bash
alembic upgrade head
pytest tests/ -v --cov=app --cov-report=term-missing --cov-fail-under=80
uvicorn app.main:app --reload
# Buka Swagger UI: http://127.0.0.1:8000/docs
```

## 6. Screenshots / Logs
- Lampirkan screenshot Swagger UI (`/docs`), hasil `pytest --cov=app`, atau output `alembic upgrade/downgrade`.
