# Sistem Informasi Akademik (SEVIMA-Mini) — Desain Arsitektur Minggu 1

Repositori ini berisi artefak perancangan arsitektur sistem informasi akademik (**SEVIMA-Mini**) untuk **Minggu 1: Eksplorasi Domain, Prompt Engineering, Class Diagram UML, Audit SOLID, dan Architecture Decision Record (ADR)**.

## Ringkasan Arsitektur

Sistem akademik SEVIMA-Mini dirancang menggunakan pendekatan **Object-Oriented Analysis & Design (OOAD)** dengan penerapan prinsip **SOLID** dan **Design Patterns** (Strategy Pattern & Factory Pattern) agar modular, mudah diuji, dan siap dikembangkan ke fase implementasi (Minggu 3–16).

Arsitektur inti memisahkan tanggung jawab menjadi tiga lapisan konseptual:
1. **Hierarki Aktor & Pengguna (Identity & Access)**: Memisahkan kontrak dasar pengguna (`User`), pengguna akademik aktif (`AcademicUser` → `Mahasiswa`, `Dosen`), pengelola sistem (`Admin`), dan pendaftar eksternal (`CalonMahasiswa`) agar tidak terjadi pelanggaran *Liskov Substitution Principle (LSP)*.
2. **Entitas Domain Akademik Inti**: Mencakup mata kuliah (`Course`), prasyarat (`CoursePrerequisite`), jadwal perkuliahan (`Schedule`), registrasi KRS (`Enrollment`), penilaian (`Grade`), dan tagihan/pembayaran (`Payment`).
3. **Layanan & Aturan Bisnis (Domain Services & Validation Engine)**: Memisahkan aturan validasi KRS dari entitas data melalui `KRSManager`, `KRSValidator`, dan antarmuka `ValidationRule` (*Strategy Pattern*), serta pembuatan objek pengguna/konversi PMB melalui `UserFactory` (*Factory Pattern*).

## Struktur Repositori

```text
.
├── diagrams/
│   ├── class-diagram-v1.mmd       # Class Diagram UML awal (iterasi v1)
│   └── class-diagram.mmd          # Class Diagram UML final (hasil audit SOLID & refactoring)
├── prompts/
│   └── minggu-1-prompts.md        # Kumpulan prompt engineering Minggu 1
├── docs/
│   ├── ai-usage-log.md            # Log penggunaan AI, perbandingan v1 vs final, dan alasan revisi
│   └── ADR-architecture-decisions.md # Architecture Decision Record (format padat 1 halaman)
└── README.md                      # Ringkasan arsitektur & analisis domain
```

## Analisis Domain (5 Modul Utama)

### 1. Modul PMB (Penerimaan Mahasiswa Baru)
Mengelola siklus pendaftaran calon mahasiswa hingga resmi diterima dan dikonversi menjadi mahasiswa aktif.
- **Entitas Utama**: `User`, `CalonMahasiswa`, `Mahasiswa`, `Admin`, `Payment`, `UserFactory`.
- **Alur & Relasi**:
  - `CalonMahasiswa` mewarisi atribut identitas dasar dari `User` namun memiliki siklus hidup terpisah dari sivitas akademika aktif (`AcademicUser`).
  - `CalonMahasiswa` melunasi biaya pendaftaran melalui `Payment` (`1` ke `0..*`).
  - `Admin` memverifikasi berkas dan status seleksi; jika lulus, `UserFactory` mengonversi data `CalonMahasiswa` menjadi instance `Mahasiswa` dengan NIM baru.

### 2. Modul KRS (Kartu Rencana Studi)
Mengelola pemilihan mata kuliah per semester oleh mahasiswa beserta validasi aturan akademik dan persetujuan Dosen Pembimbing Akademik (PA).
- **Entitas Utama**: `Mahasiswa`, `Course`, `CoursePrerequisite`, `Enrollment`, `Dosen`, `KRSManager`, `KRSValidator`, `ValidationRule`.
- **Alur & Relasi**:
  - `Mahasiswa` mengambil banyak `Course` melalui entitas asosiatif `Enrollment` (`Mahasiswa 1 -- 0..* Enrollment`, `Course 1 -- 0..* Enrollment`) yang menyimpan `statusKRS` dan `semester`.
  - Validasi KRS tidak ditanam di dalam `Mahasiswa` atau `Enrollment`, melainkan didelegasikan ke `KRSManager` → `KRSValidator` yang mengeksekusi kumpulan `ValidationRule`:
    - `MaxSKSValidationRule` (batas maksimal 24 SKS per semester).
    - `PrerequisiteValidationRule` (mengecek kelulusan `CoursePrerequisite`).
    - `DuplicateEnrollmentRule` (mencegah pengambilan mata kuliah ganda pada semester yang sama).
    - `ScheduleConflictRule` (mencegah bentrok jadwal kuliah).
  - Setelah lulus validasi, `Dosen` (sebagai Dosen PA) menyetujui (`approve`) atau menolak `Enrollment`.

### 3. Modul Jadwal (Schedule)
Mengelola penjadwalan perkuliahan (hari, jam mulai, jam selesai, dan ruangan) serta penugasan dosen pengampu.
- **Entitas Utama**: `Schedule`, `Course`, `Dosen`.
- **Alur & Relasi**:
  - `Course` memiliki satu atau lebih `Schedule` dengan relasi **Composition** (`Course 1 *-- 1..* Schedule`) karena jadwal kelas tidak bermakna tanpa mata kuliah yang dijadwalkan.
  - `Dosen` mengampu jadwal perkuliahan dengan relasi **Aggregation** (`Dosen 1 o-- 0..* Schedule`) karena objek `Schedule` tetap eksis meskipun dosen pengampu diganti.

### 4. Modul Nilai (Grade)
Mengelola pencatatan nilai hasil studi mahasiswa, konversi nilai angka ke huruf dan bobot, serta perhitungan indeks prestasi.
- **Entitas Utama**: `Grade`, `Enrollment`, `Dosen`.
- **Alur & Relasi**:
  - `Enrollment` memiliki relasi **Composition** terhadap `Grade` (`Enrollment 1 *-- 0..1 Grade`) karena nilai hanya eksis untuk pendaftaran mata kuliah yang sah dan tidak berdiri sendiri.
  - `Dosen` menginput dan memfinalisasi `Grade` (`nilaiAngka`, `nilaiHuruf`, `bobot`) untuk setiap `Enrollment` pada kelas yang diampu.

### 5. Modul Pembayaran (Payment)
Mengelola tagihan biaya pendidikan (biaya pendaftaran PMB, UKT/SPP) dan verifikasi status pelunasan sebagai prasyarat administratif pengisian KRS.
- **Entitas Utama**: `Payment`, `User` (`Mahasiswa`, `CalonMahasiswa`), `Admin`.
- **Alur & Relasi**:
  - Setiap `User` pembayar (`Mahasiswa` atau `CalonMahasiswa`) dapat memiliki banyak catatan `Payment` (`1` ke `0..*`), sementara `Payment` memiliki `idTagihan`, `jumlah`, `statusPembayaran`, dan `tanggalBayar`.
  - `Admin` memverifikasi pembayaran; status lunas (`PAID`) menjadi syarat administratif sebelum `KRSManager` mengizinkan pengajuan KRS.

## Ringkasan Matriks Relasi Entitas Inti

| Entitas Sumber | Relasi UML | Kardinalitas | Entitas Target | Justifikasi Desain |
| :--- | :--- | :---: | :--- | :--- |
| `User` | Inheritance (`<\|--`) | — | `AcademicUser`, `Admin`, `CalonMahasiswa` | Pemisahan perilaku pengguna aktif akademik vs pendaftar eksternal (LSP). |
| `AcademicUser` | Inheritance (`<\|--`) | — | `Mahasiswa`, `Dosen` | Berbagi atribut & kontrak portal akademik (`nidn`/`nim`, fakultas/prodi). |
| `Course` | Composition (`*--`) | `1` — `1..*` | `Schedule` | Siklus hidup jadwal bergantung pada mata kuliah/kelas yang dibuka. |
| `Course` | Composition (`*--`) | `1` — `0..*` | `CoursePrerequisite` | Aturan prasyarat didefinisikan sebagai bagian integral dari kurikulum mata kuliah. |
| `Enrollment` | Composition (`*--`) | `1` — `0..1` | `Grade` | Nilai tidak dapat berdiri sendiri tanpa entitas `Enrollment` terkait. |
| `Dosen` | Aggregation (`o--`) | `1` — `0..*` | `Schedule` | Penggantian dosen tidak menghapus jadwal kuliah yang sudah terdaftar. |
| `Mahasiswa` | Association (`--`) | `1` — `0..*` | `Enrollment` | Entitas asosiatif memecah relasi many-to-many antara `Mahasiswa` dan `Course`. |
| `KRSValidator` | Aggregation (`o--`) | `1` — `1..*` | `ValidationRule` | Dependency Inversion & Strategy Pattern; aturan validasi dapat ditambah tanpa mengubah validator. |

## Tautan Artefak

- [Class Diagram Awal (v1)](diagrams/class-diagram-v1.mmd)
- [Class Diagram Final (v2 — SOLID & Strategy Pattern)](diagrams/class-diagram.mmd)
- [Daftar Prompt Minggu 1](prompts/minggu-1-prompts.md)
- [AI Usage Log & Analisis Revisi](docs/ai-usage-log.md)
- [Architecture Decision Record (ADR)](docs/ADR-architecture-decisions.md)
