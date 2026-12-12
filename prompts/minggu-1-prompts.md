# Kumpulan Prompt Engineering — Minggu 1 (Desain Sistem Akademis SEVIMA-Mini)

Dokumen ini mencatat rangkaian prompt iteratif yang digunakan selama Minggu 1 untuk menganalisis domain, menghasilkan Class Diagram UML awal (`v1`), melakukan audit prinsip SOLID, merefaktor desain ke versi final (`v2`), dan menyusun Architecture Decision Record (ADR).

---

## Prompt 1 — Analisis Domain & Pemetaan Entitas
> **Tujuan**: Memahami domain sistem akademik (PMB, KRS, Jadwal, Nilai, Pembayaran) dan memetakan entitas serta batas tanggung jawab tiap modul sebelum menggambar UML.

```text
Anda adalah Senior Software Architect. Lakukan analisis domain untuk sistem informasi akademik
(mirip SEVIMA-Mini) yang mencakup 5 modul utama:
1. PMB (Penerimaan Mahasiswa Baru)
2. KRS (Kartu Rencana Studi)
3. Jadwal (Schedule)
4. Nilai (Grade)
5. Pembayaran (Payment)

Identifikasi entitas utama, atribut kunci, relasi antar entitas, serta batas tanggung jawab
setiap modul. Sajikan hasil analisis dalam format terstruktur untuk dokumentasi README.md.
```

---

## Prompt 2 — Generate Class Diagram Awal (`v1`)
> **Tujuan**: Menghasilkan draf pertama Class Diagram UML dalam format Mermaid sebagai baseline desain.

```text
Anda adalah arsitek sistem. Buat class diagram UML untuk sistem akademik dalam format Mermaid
dengan komponen berikut:
- Base class abstract User dengan subclass: Mahasiswa, Dosen, Admin, CalonMahasiswa
- Course dengan atribut kode, nama, sks, prasyarat
- Enrollment yang menghubungkan Mahasiswa dan Course serta menyimpan status KRS
- Schedule dengan atribut hari, jamMulai, jamSelesai, ruangan
- Grade dengan atribut nilaiAngka, nilaiHuruf, bobot
- Payment dengan atribut idTagihan, jumlah, statusPembayaran, tanggalBayar

Sertakan tipe data atribut, visibility modifier (+, -, #), kardinalitas relasi eksplisit,
inheritance (<|--), composition (*--), dan aggregation (o--).
```

---

## Prompt 3 — Audit SOLID, Hierarki Inheritance & Anti-Pattern
> **Tujuan**: Mengevaluasi output AI (`v1`) secara kritis untuk menemukan pelanggaran SOLID, God Object, circular dependency, dan ketidaktepatan kardinalitas.

```text
Audit class diagram Mermaid v1 berikut terhadap prinsip SOLID dan praktik terbaik OOAD:
[tempel isi diagrams/class-diagram-v1.mmd]

Periksa secara spesifik:
1. Apakah hierarki inheritance User vs CalonMahasiswa logis dan memenuhi Liskov Substitution Principle (LSP)?
2. Apakah terdapat circular dependency atau relasi redundan (1-to-many / many-to-many)?
3. Apakah ada class yang berpotensi menjadi God Object (>10 method)?
4. Di mana pelanggaran Single Responsibility Principle (SRP) dan Dependency Inversion Principle (DIP)?

Berikan daftar temuan masalah beserta rekomendasi refactoring yang konkret.
```

---

## Prompt 4 — Refactoring Validasi KRS dengan Strategy Pattern & Factory Pattern
> **Tujuan**: Memisahkan logika validasi KRS dan konversi akun PMB agar desain modular, *loosely coupled*, dan mudah diperluas.

```text
Sebagai Senior Software Architect, refactor class diagram v1 menjadi versi final (v2) dalam format Mermaid dengan perbaikan berikut:
1. Pisahkan hierarki User -> AcademicUser (Mahasiswa, Dosen) vs Admin dan CalonMahasiswa agar LSP terpenuhi.
2. Tambahkan UserFactory (Factory Pattern) untuk instansiasi user dan konversi CalonMahasiswa menjadi Mahasiswa.
3. Ganti self-reference Course prasyarat dengan entitas eksplisit CoursePrerequisite (menyimpan minNilaiHuruf).
4. Hapus relasi redundan Mahasiswa -- Course agar semua pendaftaran melalui Enrollment.
5. Pisahkan logika validasi KRS ke KRSManager, KRSValidator, dan interface ValidationRule (Strategy Pattern) dengan implementasi:
   - MaxSKSValidationRule (maksimal 24 SKS per semester)
   - PrerequisiteValidationRule (cek prasyarat mata kuliah)
   - DuplicateEnrollmentRule (cegah double enrollment)
   - ScheduleConflictRule (cegah bentrok jadwal)
6. Pastikan tidak ada class dengan >10 method dan semua kardinalitas eksplisit serta akurat.
```

---

## Prompt 5 — Penyusunan Architecture Decision Record (ADR)
> **Tujuan**: Mendokumentasikan keputusan arsitektur, pemilihan relasi UML, design pattern, dan trade-off secara padat (siap ekspor 1 halaman PDF).

```text
Susun dokumen Architecture Decision Record (ADR) yang ringkas dan padat (target 1 halaman PDF)
untuk desain Class Diagram final sistem akademik SEVIMA-Mini.
Cakup poin-poin berikut:
1. Konteks arsitektur dan permasalahan desain awal (v1)
2. Alasan struktur class & pemilihan relasi (Inheritance, Composition vs Aggregation)
3. Design pattern yang diterapkan (Strategy Pattern & Factory Pattern)
4. Trade-off desain dan mitigasi risikonya untuk fase implementasi.
```
