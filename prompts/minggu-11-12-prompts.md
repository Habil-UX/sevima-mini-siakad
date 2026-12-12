# Kumpulan Prompt Engineering — Minggu 11 & 12 (Modul Keuangan SPP & Presensi QR Code)

---

## Prompt 1 — Modul Keuangan SPP (Skema, Billing Generator, Webhook HMAC & Blokir KRS)
```text
Implementasikan Modul Keuangan (SPP) Minggu 11:
- 3 tabel SQLAlchemy + Alembic: payment_method, billing (status: unpaid/partial/paid/overdue,
  UniqueConstraint(nim, semester), due_date +14 hari), payment (transaction_id unique).
- FinanceService: generate_billing (tarif Teknik 5jt, Ekonomi 4jt), calculate_late_fee,
  process_payment (partial/paid atomik + receipt log), handle_webhook (verifikasi HMAC-SHA256),
  dashboard collection rate per prodi + grafik bulanan + top 10 tunggakan + AI recommendations.
- APScheduler cron job untuk reminder tunggakan & ArrearsValidator di KRSManager untuk blokir KRS overdue.
```

---

## Prompt 2 — Modul Presensi QR Code (JWT HS256, Rate Limit, Excel & AI Insights)
```text
Implementasikan Modul Presensi QR Code Minggu 12:
- Tabel attendance_session (jti unik anti-replay, expires_at) & attendance_record (UniqueConstraint session+nim).
- GET /api/attendance/qr/{schedule_id}: generate JWT HS256 (valid 15m hadir, 30m terlambat) + PNG QR.
- POST /api/attendance/scan: rate limiting (429), decode JWT & exp, cek enrollment kelas (403),
  cek duplikat, hitung status hadir/terlambat.
- Report per mahasiswa, warning <75% per kelas, export Excel (.xlsx via openpyxl),
  AI Attendance Insights (pola absen hari/jam + early warning), serta DatabasePresensiAdapter untuk PresensiPort.
```
