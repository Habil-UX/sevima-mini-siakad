# Architecture Decision Record (ADR-007): Desain Modul Nilai, Decimal GPA, Audit Trail & Transkrip PDF (Minggu 9–10)

**Status**: Accepted | **Tanggal**: Minggu 9–10 | **Lingkup**: `krs_detail.nilai`, `skala_nilai.lulus`, `grade_history`, `PresensiPort`, `GPACalculator`, dan Generator PDF Transkrip

---

## 1. Menyimpan Nilai di `krs_detail` vs Tabel `grades` Terpisah
- **Keputusan**: Tetap menggunakan `krs_detail.nilai` (ditambah FK `fk_krs_detail_nilai` ke `skala_nilai.huruf`) sebagai **single source of truth**, tanpa membuat tabel `grades` terpisah.
- **Alasan**: Satu baris `krs_detail` sudah merepresentasikan 1 mahasiswa + 1 mata kuliah/kelas + 1 semester, dan query prasyarat Minggu 5 sudah membaca `krs_detail.nilai`. Membuat tabel kedua berisiko menimbulkan dua sumber kebenaran yang tidak sinkron.

## 2. Asumsi Sementara Batas Kelulusan (`skala_nilai.lulus` — Minimal `C`)
- **Konteks**: Spesifikasi memuat kontradiksi *"Lulus MK jika nilai ≥ D (2.0)"*.
- **Keputusan**: Mengirimkan pertanyaan tertulis ke stakeholder ([PERTANYAAN-STAKEHOLDER-NILAI.md](PERTANYAAN-STAKEHOLDER-NILAI.md)), menggunakan asumsi sementara minimal `C` (`lulus=True` untuk A..C, `False` untuk D..E), dan menjadikan aturan kelulusan **data-driven** di kolom `skala_nilai.lulus`.

## 3. `Decimal` + `ROUND_HALF_UP` & Compute-on-Read IPK
- **Presisi**: Menggunakan `NUMERIC(3, 2)` di DB dan `Decimal` di Python dengan pembulatan **satu kali di akhir** memakai `ROUND_HALF_UP` (menghindari *binary float error* dan *banker's rounding* Python di mana `round(3.125, 2) == 3.12`, padahal aturan akademik `3.13`). API mengembalikan IPS/IPK sebagai string (`"3.08"`).
- **Compute-on-Read vs Cache**: IPK dihitung langsung saat dibaca (*compute-on-read*) melalui 3 *pure functions* (`rata`, `hitung_ips`, `hitung_ipk`) karena satu mahasiswa maksimal memiliki ~60 baris nilai (milidetik dengan index `nim`), menjamin IPK selalu mutakhir tanpa risiko *stale cache*.

## 4. Audit Trail App-Level (`GradeService`) vs Database Trigger
- **Keputusan**: Mencatat `grade_history` (*append-only*) di level aplikasi (`GradeService.input_nilai()`) dalam **satu transaksi tunggal** bersama pembaruan `krs_detail.nilai`, dilengkapi SQL View `v_riwayat_nilai`.
- **Alasan**: Database trigger tidak mengetahui `changed_by` (dosen) dan `reason` tanpa variabel sesi khusus, serta sintaksnya berbeda antara MySQL dan SQLite test. Tidak menggunakan keduanya bersamaan agar tidak terjadi log ganda.

## 5. Dependency Inversion (`PresensiPort`) & PDF Generator (ReportLab + Jinja2)
- `PresensiPort` (Protocol) diinjeksikan ke `GradeService` menggunakan `DictPresensiStub` sementara (menolak presensi `< 75%`, mengizinkan tepat `75.0%`) hingga modul Presensi QR diimplementasikan pada Minggu 12.
- Transkrip tersedia dalam 3 format: JSON (`/transcript/{nim}`), HTML resmi via Jinja2 (`/html`), dan PDF siap unduh via ReportLab (`/pdf`).
