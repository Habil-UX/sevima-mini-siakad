# Pertanyaan Klarifikasi Spesifikasi ke Stakeholder (Modul Nilai & Transkrip — Minggu 9)

**Kepada:** Dosen Pengampu / Bagian Akademik Universitas SEVIMA Mini  
**Perihal:** Klarifikasi Kontradiksi Batas Kelulusan Mata Kuliah (`D` vs `2.0`)

---

## 1. Temuan Kontradiksi pada Spesifikasi
Pada dokumen spesifikasi **Minggu 9–10 (Business Rules)** tertulis:
> *"Lulus MK jika nilai ≥ D (2.0)"*

Pada tabel skala nilai standar kampus (`skala_nilai`):
- `A = 4.00`, `B = 3.00`, **`C = 2.00`**, **`D = 1.00`**, `E = 0.00`.

Terdapat kontradiksi langsung antara huruf **`D` (bobot `1.00`)** dan angka **`2.00` (huruf `C`)**.

## 2. Dampak Bisnis & Perhitungan IPK
Perbedaan interpretasi mengubah kelulusan mata kuliah dan hasil akhir IPK (contoh kasus mahasiswa Rina: IPK `3.08` bila `D` tidak lulus vs `2.67` bila `D` lulus), yang dapat memengaruhi **Predikat Kelulusan** dan syarat **prasyarat KRS**.

## 3. Pertanyaan Konfirmasi
1. Apakah batas minimal kelulusan mata kuliah adalah **huruf `C` (bobot `2.00`)** atau **huruf `D` (bobot `1.00`)**?
2. Apakah aturan kelulusan tersebut juga berlaku seragam untuk pengecekan prasyarat mata kuliah di modul KRS?

## 4. Asumsi Sementara & Mitigasi Teknis
Sambil menunggu jawaban resmi stakeholder, sistem menggunakan **asumsi sementara minimal `C` (`bobot >= 2.00`)** yang disimpan sebagai data pada kolom boolean `skala_nilai.lulus` (`A, B, C -> True`; `D, E -> False`) sebagaimana dicatat di [ADR-007](ADR-007-grades-decimal-audit-and-pdf.md). Bila keputusan resmi berbeda, perubahan cukup dilakukan dengan memperbarui 1 baris data di `skala_nilai` tanpa mengubah kode aplikasi.
