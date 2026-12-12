# Architecture Decision Record (ADR-001): Desain Arsitektur UML Sistem Akademik SEVIMA-Mini

**Status**: Accepted (Updated Week 2) | **Lingkup**: Class, Use Case & Sequence Architecture (PMB, KRS, Jadwal, Nilai, Pembayaran)

---

## 1. Konteks Arsitektur
Sistem informasi akademik (**SEVIMA-Mini**) menangani alur bisnis kritis mulai dari PMB, pengisian & validasi KRS, penjadwalan, penilaian, hingga pembayaran. Pada desain awal (`v1`), pewarisan peran datar melanggar LSP, `Mahasiswa` menjadi *God Object* (11 method), dan prasyarat mata kuliah memakai *self-reference* rawan siklik. Pada **Minggu 2**, pemodelan skenario dinamis (Use Case & Sequence Diagram) juga menuntut pemisahan lapisan *Application Service/Controller* serta penanganan kegagalan (*alternate flow*) yang eksplisit.

---

## 2. Keputusan Arsitektur: Struktur Class, Relasi & Layering

### A. Hierarki Inheritance Berbasis Perilaku (`User` → `AcademicUser`)
- Memisahkan `User` (autentikasi & profil dasar) dari `AcademicUser` (kontrak portal akademik untuk `Mahasiswa` dan `Dosen`), sementara `Admin` dan `CalonMahasiswa` mewarisi `User` langsung untuk menegakkan **Liskov Substitution Principle (LSP)**.

### B. Pemilihan Relasi UML: Composition (`*--`) vs Aggregation (`o--`) vs Association (`--`)
- **Composition (`*--`)** (*strong lifecycle ownership*): `Course *-- Schedule`, `Course *-- CoursePrerequisite` (menyimpan `minNilaiHuruf` & mencegah self-loop), dan `Enrollment *-- Grade`.
- **Aggregation (`o--`)** (*independent lifecycle*): `Dosen o-- Schedule`, `Dosen o-- Mahasiswa` (PA), serta `KRSValidator o-- ValidationRule`.
- **Associative & Polymorphic Association**: Hubungan *many-to-many* `Mahasiswa`–`Course` satu pintu melalui `Enrollment`; tagihan PMB dan UKT disatukan secara polimorfik melalui `User (1) -- (0..*) Payment`.

### C. Lapisan Application Service & Controller (Refinement Minggu 2)
- Untuk menyinkronkan kontrak pemanggilan pada Sequence Diagram tanpa membebani entitas domain, ditambahkan layanan terfokus (masing-masing ≤ 4 method): `SistemPMB`, `PaymentService`, `NotificationService`, dan `KRSController` (mendelegasikan ke `KRSManager`).

---

## 3. Design Pattern yang Diterapkan

| Pattern | Komponen | Masalah yang Diselesaikan | Prinsip SOLID |
| :--- | :--- | :--- | :--- |
| **Strategy Pattern** | `KRSManager`, `KRSValidator`, `ValidationRule` + 4 rule konkret (`MaxSKS`, `Prerequisite`, `DuplicateEnrollment`, `ScheduleConflict`) | Memisahkan aturan validasi KRS (maks 24 SKS, prasyarat, double enrollment, jadwal bentrok via `cekJadwalBentrok()`) dari entitas domain. | **SRP**, **OCP**, **DIP** |
| **Factory Pattern** | `UserFactory` (`createUser`, `konversiKeMahasiswa`) | Memusatkan instansiasi user & konversi `CalonMahasiswa` → `Mahasiswa` agar `SistemPMB` & `Admin` tidak terikat konstruktor konkret. | **SRP**, **DIP** |
| **Observer Pattern & DIP** | `KRSManager`, `KRSObserver`, `NotificationService`, `NotificationChannel`, `EmailChannel` | Memisahkan pengiriman notifikasi perubahan status KRS/PMB secara *loosely coupled* & asinkron melalui abstraksi kanal notifikasi. | **OCP**, **DIP** |
| **Facade / Controller** | `KRSController`, `SistemPMB` | Menjadi orkestrator titik masuk skenario bisnis, *eager loading* konteks data, dan penanganan *alternate flow* (`Draft` / pembatalan). | **SRP**, **ISP** |

---

## 4. Trade-off Desain & Mitigasi

1. **Jumlah Class Bertambah vs Kemudahan Maintenance**: Penambahan Strategy Rules, `UserFactory`, dan service layer menambah jumlah class dari 10 (`v1`) menjadi 24 (`v2.1`). *Mitigasi*: Semua class kecil (≤ 4 method), mudah diuji secara terisolasi, dan diorganisir dalam paket (`models/`, `services/`, `controllers/`, `factories/`).
2. **Validasi Modular vs Performa Query DB**: Pemisahan rule validasi berpotensi memicu query berulang. *Mitigasi*: `KRSController` melakukan *eager loading* status pembayaran, `existingEnrollments`, `riwayatNilai`, dan `schedules` sebelum memanggil `KRSValidator.validateAll()`.
3. **Konsistensi State pada Alternate Flow**: Kegagalan pembayaran PMB atau penolakan KRS berisiko meninggalkan state tidak konsisten. *Mitigasi*: Transaksi gagal secara eksplisit mengembalikan status ke `DIBATALKAN` (PMB) atau mempertahankan status `Draft` (KRS) disertai notifikasi via `NotificationService`.
