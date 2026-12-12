# Kumpulan Prompt Engineering — Minggu 4 (Refinement PMB, DB Row-Lock NIM & Pytest)

Dokumen ini mencatat prompt lanjutan Minggu 4 untuk menyempurnakan modul PMB sesuai materi *State Machine*, *Race Condition Handling* berbasis database, *Swagger OpenAPI*, dan pengujian `pytest --cov-fail-under=80`.

---

## Prompt 1 — Refactor NIM Generator ke Tabel `nim_counter` (Database Row Lock)
> **Tujuan**: Menghapus `threading.Lock` Python yang tidak aman di lingkungan multi-worker dan memindahkan locking sepenuhnya ke database.

```text
Refactor app/services/nim_generator.py agar tidak lagi menggunakan Python threading.Lock:
1. Tambahkan model NimCounter (tabel nim_counter) dengan composite primary key (tahun, kode_prodi)
   dan kolom last_number (int, default=0).
2. Di generate_nim(tahun, kode_prodi, db), query NimCounter dengan SELECT ... FOR UPDATE
   (pada MySQL/PostgreSQL), buat baris baru dengan eksplisit last_number=0 jika belum ada,
   increment +1 (cek batas <= 9999), lalu panggil db.flush() (JANGAN db.commit()).
3. Biarkan commit() dan rollback() hanya dilakukan oleh pemanggil (approve) dalam satu transaksi atomik,
   dengan retry pada IntegrityError sebagai safety net.
```

---

## Prompt 2 — State Machine PMB, Endpoint Reject & Swagger Responses
> **Tujuan**: Melengkapi transisi status (`pending` -> `approved`/`rejected`) dengan `409 Conflict` pada terminal state dan dokumentasi OpenAPI.

```text
Lengkapi PMBService dan router /api/pmb:
1. Tambahkan endpoint PUT /api/pmb/reject/{id} (pending -> rejected, idempotent jika sudah rejected,
   409 Conflict jika sudah approved, 404 jika tidak ditemukan).
2. Pada PUT /api/pmb/approve/{id}, gunakan row-lock (with_for_update) saat mengambil calon_mahasiswa,
   kembalikan 200 OK idempotent jika sudah approved, 409 Conflict jika status rejected,
   400 Bad Request jika data prodi tidak valid, dan 404 jika ID tidak ditemukan.
3. Lengkapi parameter summary, description, dan responses={400, 404, 409} pada setiap endpoint
   agar dokumentasi Swagger UI (/docs) informatif.
```

---

## Prompt 3 — Penguatan Pytest Idempotency, Reset Per Prodi & Coverage Gate 80%
> **Tujuan**: Memverifikasi bahwa re-approve tidak menaikkan counter NIM, urutan reset per prodi, dan seluruh cabang error teruji.

```text
Perluas tests/test_pmb.py dengan pola Arrange-Act-Assert:
1. Perkuat test_approve_idempotent: approve pendaftar 1 dua kali (-0001), lalu approve pendaftar 2
   dan pastikan pendaftar 2 mendapat -0002 (bukan -0003) untuk membuktikan nim_counter tidak naik saat re-approve.
2. Tambahkan test_nim_sequence_resets_per_prodi (prodi 001 mulai 0001, prodi 002 juga mulai 0001).
3. Tambahkan test_reject_endpoint_and_terminal_state_conflict (reject 200, re-reject idempotent,
   reject approved -> 409, approve rejected -> 409, reject 9999 -> 404).
Jalankan pytest tests/ -v --cov=app --cov-report=term-missing --cov-fail-under=80.
```
