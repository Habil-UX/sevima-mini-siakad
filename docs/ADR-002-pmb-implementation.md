# Architecture Decision Record (ADR-002): Keputusan Implementasi Modul PMB (Minggu 3)

**Status**: Accepted | **Tanggal**: Minggu 3 | **Lingkup**: Backend FastAPI, Skema 3 Tabel, Validasi HTTP 400 vs 422, NIM Generator

---

## 1. Konteks
Pada fase implementasi **Minggu 3 (Modul PMB)**, desain UML Minggu 1–2 diterjemahkan ke kode backend Python. Muncul tiga keputusan teknis utama: (1) pemodelan tabel `jalur_masuk` terpisah vs kolom Enum, (2) status kode HTTP validasi Pydantic (`400 Bad Request` vs default FastAPI `422 Unprocessable Entity`), dan (3) strategi *concurrency* pada generator NIM di SQLite/RDBMS.

## 2. Keputusan Arsitektur
1. **Skema 3 Tabel Relasional (`program_studi`, `jalur_masuk`, `calon_mahasiswa`)**:
   - Memisahkan `jalur_masuk` menjadi tabel referensi tersendiri dengan Foreign Key `calon_mahasiswa.jalur_masuk_id` (dan `PRAGMA foreign_keys=ON` pada SQLite) serta `create_constraint=True` pada `Enum(StatusPendaftaran)` agar SQLite menegakkan `CHECK` constraint di level database.
   - Endpoint `POST /api/pmb/register` mendukung input `jalur_masuk_id` (kontrak 3 tabel) sekaligus fallback teks `jalur_masuk` (`SNBP`/`SNBT`/`Mandiri`) untuk kompatibilitas maksimal.
2. **Custom Validation Handler HTTP `400 Bad Request` (Menggantikan Default `422`)**:
   - FastAPI secara default mengembalikan `422` untuk error validasi Pydantic. Karena spesifikasi pengujian tugas (`test_invalid_phone_format`, `test_invalid_email_format`) mengharapkan `400 Bad Request`, didaftarkan `@app.exception_handler(RequestValidationError)` di `app/main.py` agar seluruh error validasi input mengembalikan `400` dengan pesan ramah pengguna tanpa membocorkan *stack trace*.
3. **NIM Generator Thread-Safe & Idempotent**:
   - Format `[Tahun:4][Kode Prodi:3]-[Running Number:4]` (`2026001-0001`). Menggunakan `threading.Lock()` in-process, `SELECT ... WITH FOR UPDATE` untuk PostgreSQL/MySQL, transaksi standar SQLAlchemy + retry pada `IntegrityError` untuk SQLite, serta pengecekan idempotent (`status == approved and nim`).

## 3. Konsekuensi & Trade-off
- **Positif**: Penambahan jalur masuk baru di masa depan (misal: *Beasiswa*, *Transfer*) cukup menambah baris di tabel `jalur_masuk` tanpa migrasi skema; seluruh kontrak pengujian lulus dengan coverage ≥ 80%.
- **Trade-off**: Klien API yang terbiasa dengan default `422` FastAPI perlu mengacu pada kontrak `400` yang terdokumentasi di Swagger UI (`/docs`) dan ADR ini.
