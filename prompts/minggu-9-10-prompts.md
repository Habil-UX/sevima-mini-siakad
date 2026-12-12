# Kumpulan Prompt Engineering — Minggu 9 & 10 (Modul Nilai & Transkrip PDF)

---

## Prompt 1 — Identifikasi Ambiguitas Spesifikasi & Skema `grade_history` / `skala_nilai`
```text
Sebelum menulis kode, daftarkan seluruh ambiguitas pada spesifikasi Modul Nilai & Transkrip
(khususnya aturan "Lulus MK jika nilai >= D (2.0)").
Lalu buat migrasi Alembic untuk:
- Menambah kolom skala_nilai.lulus (Boolean) dan mengubah bobot menjadi Numeric(3, 2).
- Menambah Foreign Key krs_detail.nilai -> skala_nilai.huruf.
- Membuat tabel append-only grade_history (id, grade_id FK krs_detail.id, nilai_lama nullable,
  nilai_baru, changed_by FK dosen.id, changed_at UTC, reason) serta SQL View v_riwayat_nilai.
```

---

## Prompt 2 — `PresensiPort` (DIP), `GradeService` (5 Langkah Atomik) & `GPACalculator` (`Decimal`)
```text
Implementasikan:
1. PresensiPort Protocol + DictPresensiStub (tolak presensi < 75%, izinkan tepat 75%).
2. GradeService.input_nilai(dosen_id, kelas_id, nim, huruf, reason) dengan urutan:
   is_pengampu (403) -> lock krs_detail (404) -> cek presensi -> idempotent no-op ->
   wajib reason saat edit + insert grade_history & update krs_detail.nilai dalam 1 transaksi.
3. 3 pure functions (rata, hitung_ips, hitung_ipk) memakai Decimal + ROUND_HALF_UP
   (hindari float, banker's rounding, max() string huruf, dan ZeroDivisionError) + NilaiRepo + GPACalculator.
```

---

## Prompt 3 — Transkrip PDF (ReportLab + Jinja2 HTML), Form Web Dosen & 10+ Kasus Uji + Hypothesis
```text
Implementasikan get_transcript(nim) dengan predikat kelulusan (Cum Laude >= 3.50, Sangat Memuaskan 3.00-3.49, dst.),
template HTML resmi app/templates/transcript.html, generator PDF ReportLab app/utils/pdf_generator.py,
form web dosen /dosen/input-nilai, serta REST API /api/grades (header X-Dosen-Id, return IPK/IPS sebagai string).
Buat 11+ kasus parametrized IPK/IPS (termasuk 3.125 -> 3.13, contoh Rina, MK diulang, swap skala D lulus),
3 Hypothesis property tests (0<=IPK<=4, tambah A tidak turunkan IPK, order-independence), dan uji download PDF.
```
