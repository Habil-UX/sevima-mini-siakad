# Architecture Decision Record (ADR-008): Modul Keuangan SPP (HMAC Webhook & KRS Block) & Presensi QR Code (JWT Anti-Replay) — Minggu 11–12

**Status**: Accepted | **Tanggal**: Minggu 11–12 | **Lingkup**: `billing`/`payment`/`payment_method`, `ArrearsValidator`, `APScheduler`, `attendance_session`/`attendance_record`, JWT HS256 QR, `DatabasePresensiAdapter`

---

## 1. Modul Keuangan (Minggu 11)
- **Skema 3 Tabel & State Pembayaran**: `payment_method`, `billing` (`unpaid` → `partial` → `paid` / `overdue`, `UniqueConstraint(nim, semester)`), dan `payment` (`transaction_id` unik untuk idempotensi webhook).
- **Keamanan Webhook (HMAC-SHA256)**: `POST /api/finance/webhook/payment` memverifikasi header `X-Webhook-Signature` memakai `hmac.compare_digest` sebelum memanggil `process_payment()` dalam satu transaksi atomik.
- **Integrasi Blokir KRS (Open/Closed Principle)**: Menambahkan `ArrearsValidator` pada Chain of Responsibility `KRSManager` tanpa mengubah kode inti `KRSManager`; mahasiswa dengan tagihan `overdue` otomatis diblokir saat mengisi KRS.
- **Scheduled Jobs & AI Insights**: `APScheduler` (`app/services/scheduler_jobs.py`) menjadwalkan perhitungan denda & reminder tunggakan harian; `/api/finance/dashboard` menyajikan *collection rate* per prodi, grafik bulanan, top 10 tunggakan, dan rekomendasi AI.

## 2. Modul Presensi QR Code (Minggu 12)
- **JWT HS256 + `jti` Anti-Replay**: `GET /api/attendance/qr/{schedule_id}` membuat sesi baru di `attendance_session` dengan `session_token_jti` unik, meng-encode JWT (`iat`, `on_time_until` +15 menit, `exp` +30 menit), dan mengembalikan gambar PNG QR.
- **Validasi 5 Tahap + Rate Limiting**: `POST /api/attendance/scan` menerapkan *sliding-window rate limiter* (`429` anti-spam), verifikasi tanda tangan & kadaluarsa JWT, verifikasi `jti` aktif, verifikasi *enrollment* pada `krs_detail` (`403` mencegah scan kelas orang lain), cek duplikat (`uq_attendance_session_nim`), serta status `hadir` (≤ 15 menit) vs `terlambat` (15–30 menit).
- **Dependency Inversion Terpenuhi (`DatabasePresensiAdapter`)**: Mengimplementasikan `PresensiPort` dari Minggu 9 menggunakan data riil `attendance_session` & `attendance_record`, dilengkapi ekspor Excel `.xlsx` (`openpyxl`) dan AI Attendance Insights (pola absen per hari/jam & *early warning* `< 75%`).
