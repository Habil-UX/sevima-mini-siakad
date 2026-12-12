# Architecture Decision Record (ADR-004): State Machine KRS, Transaksi ACID & Concurrency Control (Minggu 6)

**Status**: Accepted | **Tanggal**: Minggu 6 | **Lingkup**: State Machine `KRSStatus`, Transaksi `submit`/`approve`/`revise`, Optimistic & Pessimistic Locking, Property-Based Testing

---

## 1. Konteks
Pada Minggu 6, alur persetujuan KRS (`DRAFT → SUBMITTED → APPROVED / REVISION`) harus menegakkan aturan transisi secara ketat, mencegah *race condition* antar-tab (misalnya mahasiswa mengedit KRS tepat saat Dosen PA menyetujui), serta menjamin konsistensi pencatatan audit dan notifikasi.

## 2. Keputusan Arsitektur

### A. Custom Transition Table vs Library Eksternal (`python-statemachine` / `transitions`)
- **Keputusan**: Menggunakan **Transition Table** (`KRS_TRANSITION_TABLE: dict[(KRSStatus, actor), set[KRSStatus]]`) dengan dua method pada model `KRS`: `check_transition()` (untuk *fail-fast* sebelum validasi berat) dan `transition()` (satu-satunya tempat yang boleh memutasi `krs.status`).
- **Alasan**: Untuk 4 state dan 4 transisi valid, custom table memiliki 0 dependency tambahan, mudah diuji secara *exhaustive* (28 kombinasi ilegal), dan mudah dijelaskan saat Viva. Library eksternal baru diperlukan jika state dan callback tumbuh jauh lebih kompleks.

### B. Otorisasi Dua Lapis (Role + Ownership)
- **Layer 1 (Role)**: Diatur oleh Transition Table (`mahasiswa` hanya boleh `submit`; `dosen_pa` hanya boleh `approve` dan `revise`).
- **Layer 2 (Ownership)**: `KRSManager` memverifikasi bahwa `dosen_pa_id` yang menyetujui/merevisi cocok dengan `krs.dosen_pa_id` (mengembalikan `403 Forbidden` via `ForbiddenError` jika bukan pembimbing mahasiswa terkait).

### C. Transaksi ACID Tunggal & Notifikasi Berbasis Baris Database
- `approve_krs()` dan `revise_krs()` membungkus perubahan status, timestamp UTC (`approved_at`), insert `KRSAuditLog`, dan insert `KRSNotification` dalam **satu transaksi SQLAlchemy tunggal** (`commit()` di akhir, `rollback()` pada setiap exception).
- Notifikasi disimpan sebagai **baris tabel `krs_notification`** (bukan mengirim email langsung di dalam transaksi) karena email yang terlanjur terkirim tidak dapat di-*rollback* bila transaksi gagal; pengiriman nyata akan direfaktor memakai Observer Pattern di Minggu 7.

### D. Dual Concurrency Control (Pessimistic `FOR UPDATE` + Optimistic `version_id_col`)
- **Pessimistic Locking**: Seluruh method mutasi (`add_course`, `remove_course`, `submit_krs`, `approve_krs`, `revise_krs`) mengunci baris `krs` yang sama via `with_for_update()` sebelum mengecek status.
- **Optimistic Locking**: Kolom `krs.version` dikonfigurasi dengan SQLAlchemy `version_id_col`. Pada `add_course` dan `remove_course`, `krs.updated_at` disentuh secara eksplisit agar `version` selalu naik saat `krs_detail` berubah—melindungi Dosen PA dari *stale UI* (`409 Conflict`).

### E. Hierarki Exception Polimorfik & Property-Based Testing
- Seluruh error domain mewarisi `KRSError` (`400`), `ForbiddenError` (`403`), `KRSNotFoundError` (`404`), `TransitionError` (`409`), `KRSLockedError` (`409`) dan ditangani oleh **satu** `@app.exception_handler(KRSError)` di `app/main.py`.
- Pengujian `hypothesis` (1.000 kombinasi acak) dijalankan *in-memory* tanpa DB dengan dua asersi (*safety* `total <= 24` & *soundness* penolakan) serta *independent slot-set oracle* untuk jadwal bentrok.

## 3. Keterbatasan Jujur (Risks & Limitations)
1. `dosen_pa_id` sementara dikirim via request body karena modul autentikasi/login belum diimplementasikan (akan diambil dari JWT/session setelah modul auth tersedia).
2. Pengujian otomatis memakai SQLite in-memory yang tidak menegakkan `FOR UPDATE`; *row-level locking* perlu diverifikasi manual di MySQL InnoDB.
