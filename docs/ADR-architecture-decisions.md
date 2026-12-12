# Architecture Decision Record (ADR-001): Desain Class Diagram & Pola Arsitektur Sistem Akademik SEVIMA-Mini

**Status**: Accepted | **Tanggal**: Minggu 1 | **Lingkup**: Domain Model & Core Class Architecture (PMB, KRS, Jadwal, Nilai, Pembayaran)

---

## 1. Konteks Arsitektur
Sistem informasi akademik (**SEVIMA-Mini**) mengelola alur bisnis kritis mulai dari Penerimaan Mahasiswa Baru (PMB), pengisian & validasi Kartu Rencana Studi (KRS), penjadwalan kuliah, penilaian, hingga pembayaran tagihan. Pada iterasi desain awal (`v1`), seluruh peran pengguna diletakkan dalam hierarki pewarisan datar, logika validasi KRS tertanam di dalam entitas `Mahasiswa` (11 method — indikasi *God Object*), dan relasi prasyarat mata kuliah menggunakan *self-reference* langsung yang rawan *circular dependency*. Diperlukan keputusan arsitektur berbasis prinsip **SOLID** agar desain bersih, mudah diuji, dan siap diimplementasikan pada Minggu 3–16.

---

## 2. Keputusan Arsitektur: Struktur Class & Relasi UML

### A. Hierarki Inheritance Berbasis Perilaku (`User` → `AcademicUser`)
- **Keputusan**: Memisahkan `User` (autentikasi & profil dasar) dari `AcademicUser` (kontrak portal akademik untuk `Mahasiswa` dan `Dosen`), sementara `Admin` dan `CalonMahasiswa` mewarisi `User` secara langsung.
- **Alasan**: Memenuhi **Liskov Substitution Principle (LSP)**. `CalonMahasiswa` tidak dipaksa mewarisi perilaku portal akademik aktif, sehingga transisi status dari pendaftar ke mahasiswa aktif menjadi eksplisit tanpa tumpang tindih peran.

### B. Pemilihan Relasi: Composition (`*--`) vs Aggregation (`o--`) vs Association (`--`)
- **Composition (`*--`)** digunakan untuk kepemilikan siklus hidup yang kuat (*strong ownership*):
  - `Course (1) *-- (1..*) Schedule`: Jadwal kelas tidak bermakna tanpa mata kuliah yang dijadwalkan.
  - `Course (1) *-- (0..*) CoursePrerequisite`: Aturan prasyarat (beserta `minNilaiHuruf`) merupakan bagian integral dari definisi mata kuliah dan mencegah *direct self-loop* pada `Course`.
  - `Enrollment (1) *-- (0..1) Grade`: Nilai hanya eksis untuk pendaftaran mata kuliah yang sah.
- **Aggregation (`o--`)** digunakan untuk kepemilikan lemah (*shared/independent lifecycle*):
  - `Dosen (1) o-- (0..*) Schedule` dan `Dosen (1) o-- (0..*) Mahasiswa`: Pergantian dosen pengampu atau Dosen PA tidak menghapus data jadwal maupun mahasiswa.
  - `KRSValidator (1) o-- (1..*) ValidationRule`: Aturan validasi disuntikkan (*injected*) secara modular dan dapat dipakai ulang.
- **Associative Class (`Enrollment`)**: Memecah relasi *many-to-many* antara `Mahasiswa` dan `Course` secara satu pintu untuk menghilangkan relasi redundan, serta menyatukan tagihan melalui `User (1) -- (0..*) Payment` secara polimorfik (mencakup tagihan PMB dan UKT).

---

## 3. Design Pattern yang Diterapkan

| Pattern | Komponen | Masalah yang Diselesaikan | Prinsip SOLID |
| :--- | :--- | :--- | :--- |
| **Strategy Pattern** | `KRSManager`, `KRSValidator`, `ValidationRule`, `MaxSKSValidationRule`, `PrerequisiteValidationRule`, `DuplicateEnrollmentRule`, `ScheduleConflictRule` | Memisahkan aturan validasi KRS (maks 24 SKS, cek prasyarat, cegah *double enrollment*, cek jadwal bentrok) dari entitas `Mahasiswa` & `Enrollment`. | **SRP**, **OCP**, **DIP** |
| **Factory Pattern** | `UserFactory` (`createUser`, `convertToMahasiswa`) | Memusatkan logika pembuatan objek peran pengguna serta konversi `CalonMahasiswa` menjadi `Mahasiswa` (termasuk penetapan NIM) agar `Admin` tidak terikat langsung pada konstruktor konkret. | **SRP**, **DIP** |

---

## 4. Trade-off Desain & Mitigasi

1. **Peningkatan Jumlah Class (Kompleksitas Struktural vs Maintainability)**
   - *Trade-off*: Penerapan Strategy Pattern (`ValidationRule` + 4 concrete rules + `ValidationResult`), `AcademicUser`, `CoursePrerequisite`, dan `UserFactory` menambah jumlah class dari 10 (`v1`) menjadi 20 (`v2`).
   - *Justifikasi & Mitigasi*: Overhead ini sebanding dengan kemudahan pengujian unit (*unit testing*) per aturan validasi dan kemudahan menambah kebijakan akademik baru tanpa menyentuh kode inti. Struktur folder paket (`models/`, `services/krs/`, `factories/`) akan menjaga navigasi kode tetap rapi.
2. **Eksekusi Validasi Berantai vs Performa Query Database**
   - *Trade-off*: Memisahkan aturan validasi ke beberapa class independen berpotensi memicu beberapa query berulang (misalnya mengambil riwayat `Grade` dan `Schedule` secara terpisah).
   - *Mitigasi*: Pada fase implementasi, `KRSManager` dapat melakukan *eager loading* konteks pendaftaran (`existingEnrollments`, riwayat nilai, dan jadwal) sebelum meneruskannya ke `KRSValidator.validateAll()`.
3. **Polimorfisme `User` – `Payment`**
   - *Trade-off*: Menautkan `Payment` ke `User` berarti secara tipe statis `Dosen`/`Admin` juga mewarisi relasi tersebut.
   - *Mitigasi*: Validasi otorisasi jenis tagihan (`PMB` hanya untuk `CalonMahasiswa`, `UKT` hanya untuk `Mahasiswa`) ditegakkan pada lapisan layanan pembayaran (*Billing/Payment Service*).
