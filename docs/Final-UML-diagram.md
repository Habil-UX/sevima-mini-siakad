# Laporan Final UML Diagram — Sistem Informasi Akademik (SEVIMA-Mini)

> **Catatan Ekspor PDF**: Dokumen ini dirancang rapi dan siap diekspor menjadi `docs/Final-UML-diagram.pdf` (misalnya melalui VS Code Markdown PDF / Mermaid CLI / browser Print to PDF).

---

## 1. Ringkasan Arsitektur Sistem

**SEVIMA-Mini** adalah rancangan arsitektur sistem informasi akademik berbasis **Object-Oriented Analysis & Design (OOAD)** dengan penerapan prinsip **SOLID** (*Single Responsibility, Open/Closed, Liskov Substitution, Interface Segregation, Dependency Inversion*) serta pola desain **Strategy Pattern** dan **Factory Pattern**.

Sistem dibagi menjadi lima modul utama yang saling terintegrasi:
1. **PMB (Penerimaan Mahasiswa Baru)**: Registrasi pendaftar, validasi berkas, pembayaran pendaftaran, seleksi, dan konversi akun menjadi `Mahasiswa` aktif.
2. **KRS (Kartu Rencana Studi)**: Pengajuan mata kuliah per semester dengan validasi otomatis (prasyarat, batas 24 SKS, cegah duplikasi, dan deteksi jadwal bentrok) serta persetujuan Dosen PA.
3. **Jadwal (Schedule)**: Manajemen jadwal kuliah, ruangan, dosen pengampu, dan deteksi konflik jadwal (`cekJadwalBentrok()`).
4. **Nilai (Grade)**: Pencatatan nilai angka, konversi huruf & bobot, serta perhitungan IPK/transkrip.
5. **Pembayaran (Payment)**: Pengelolaan tagihan PMB dan UKT sebagai syarat aktivasi akun serta akses KRS.

Seluruh diagram di bawah ini telah diaudit dan disinkronkan 100% antara nama aktor, entitas, layanan, atribut, dan method.

---

## 2. Class Diagram Final (Struktur Statis — SOLID & Design Patterns)

Class Diagram final (`diagrams/class-diagram.mmd`) memisahkan hierarki pengguna (`User` → `AcademicUser` vs `Admin` & `CalonMahasiswa`), entitas inti domain, lapisan layanan (`SistemPMB`, `PaymentService`, `NotificationService`, `KRSController`, `KRSManager`), serta mesin validasi KRS berbasis **Strategy Pattern** (`KRSValidator` + `ValidationRule`). Seluruh class dijaga ramping (≤ 4 method) tanpa *God Object* maupun *circular dependency*.

```mermaid
classDiagram
    %% --- 1. User & Role Hierarchy (LSP-Compliant) ---
    class User {
        <<abstract>>
        #String idUser
        #String nama
        #String email
        #String passwordHash
        +login(email: String, password: String) Boolean
        +logout() void
        +updateProfile(nama: String, email: String) void
    }

    class AcademicUser {
        <<abstract>>
        #String fakultas
        #String programStudi
        +aksesPortalAkademik() void
        +getProgramStudi() String
    }

    class Mahasiswa {
        -String nim
        -int angkatan
        -int semesterAktif
        -double ipk
        -String statusAktif
        +lihatJadwal() List~Schedule~
        +lihatTranskrip() List~Grade~
        +getIPK() double
        +isAktif() Boolean
    }

    class Dosen {
        -String nidn
        -String jabatanFungsional
        +inputNilai(enrollment: Enrollment, nilaiAngka: double) Grade
        +lihatJadwalMengajar() List~Schedule~
        +getDaftarBimbingan() List~Mahasiswa~
    }

    class Admin {
        -String idAdmin
        -String unitKerja
        +kelolaCourse(course: Course) void
        +kelolaJadwal(schedule: Schedule) void
        +verifikasiPMB(calon: CalonMahasiswa) Boolean
        +verifikasiPembayaran(payment: Payment) Boolean
    }

    class CalonMahasiswa {
        -String noPendaftaran
        -String asalSekolah
        -String jalurMasuk
        -String statusSeleksi
        -String programStudiPilihan
        +daftarPMB(dataDiri: Map, programStudiPilihan: String) void
        +uploadBerkas(dokumen: String) Boolean
        +lihatStatusSeleksi() String
    }

    class UserFactory {
        <<factory>>
        +createUser(role: String, data: Map) User
        +konversiKeMahasiswa(calon: CalonMahasiswa, nim: String) Mahasiswa
    }

    %% --- 2. Core Academic Domain Entities ---
    class Course {
        -String kode
        -String nama
        -int sks
        -int kuota
        +getSKS() int
        +cekKuotaTersedia(jumlahTerdaftar: int) Boolean
        +getInfoCourse() String
    }

    class CoursePrerequisite {
        -String idPrerequisite
        -String minNilaiHuruf
        -Boolean isWajib
        +isFulfilledBy(riwayatNilai: List~Grade~) Boolean
    }

    class Schedule {
        -String idSchedule
        -String hari
        -String jamMulai
        -String jamSelesai
        -String ruangan
        +cekJadwalBentrok(other: Schedule) Boolean
        +updateRuangan(ruanganBaru: String) void
    }

    class Enrollment {
        -String idEnrollment
        -String semester
        -String statusKRS
        -Date tanggalDaftar
        +ubahStatus(statusBaru: String) void
        +getStatusKRS() String
        +isApproved() Boolean
    }

    class Grade {
        -String idGrade
        -double nilaiAngka
        -String nilaiHuruf
        -double bobot
        -Date tanggalInput
        +konversiNilaiHuruf() String
        +hitungBobot() double
        +isLulus() Boolean
    }

    class Payment {
        -String idTagihan
        -double jumlah
        -String statusPembayaran
        -Date tanggalBayar
        -String jenisTagihan
        +prosesPembayaran(metode: String) Boolean
        +isLunas() Boolean
        +cetakBuktiBayar() String
    }

    %% --- 3. Application Services & Controllers ---
    class SistemPMB {
        <<service>>
        -UserFactory userFactory
        -PaymentService paymentService
        -NotificationService notificationService
        +validasiKelengkapanBerkas(calon: CalonMahasiswa) Boolean
        +prosesSeleksi(calon: CalonMahasiswa) Boolean
        +konversiKeMahasiswa(calon: CalonMahasiswa, nim: String) Mahasiswa
        +batalkanPendaftaran(noPendaftaran: String) void
    }

    class PaymentService {
        <<service>>
        +buatTagihan(user: User, jumlah: double, jenisTagihan: String) Payment
        +prosesPembayaran(idTagihan: String, metode: String) Boolean
        +verifikasiPembayaran(payment: Payment) Boolean
    }

    class NotificationService {
        <<service>>
        +kirimNotifikasi(penerima: User, pesan: String) void
        +kirimEmail(email: String, subjek: String, isi: String) Boolean
    }

    class KRSController {
        <<controller>>
        -KRSManager krsManager
        +ajukanKRS(mahasiswa: Mahasiswa, course: Course, semester: String) Enrollment
        +reviewKRS(enrollment: Enrollment) Enrollment
        +approveKRS(dosen: Dosen, enrollment: Enrollment) Boolean
        +tolakKRS(dosen: Dosen, enrollment: Enrollment, alasan: String) void
    }

    %% --- 4. KRS Service & Strategy Pattern ---
    class KRSManager {
        <<service>>
        -KRSValidator validator
        -NotificationService notificationService
        +ajukanKRS(mahasiswa: Mahasiswa, course: Course, semester: String) Enrollment
        +batalkanKRS(enrollment: Enrollment) void
        +approveKRS(dosen: Dosen, enrollment: Enrollment) Boolean
        +tolakKRS(dosen: Dosen, enrollment: Enrollment, alasan: String) void
    }

    class KRSValidator {
        -List~ValidationRule~ rules
        +addRule(rule: ValidationRule) void
        +removeRule(rule: ValidationRule) void
        +validateAll(mahasiswa: Mahasiswa, course: Course, existing: List~Enrollment~) ValidationResult
    }

    class ValidationRule {
        <<interface>>
        +validate(mahasiswa: Mahasiswa, course: Course, existing: List~Enrollment~) ValidationResult
    }

    class ValidationResult {
        -Boolean valid
        -String errorCode
        -String message
        +isValid() Boolean
        +getMessage() String
    }

    class MaxSKSValidationRule {
        -int maxSKS
        +validate(mahasiswa: Mahasiswa, course: Course, existing: List~Enrollment~) ValidationResult
    }

    class PrerequisiteValidationRule {
        +validate(mahasiswa: Mahasiswa, course: Course, existing: List~Enrollment~) ValidationResult
    }

    class DuplicateEnrollmentRule {
        +validate(mahasiswa: Mahasiswa, course: Course, existing: List~Enrollment~) ValidationResult
    }

    class ScheduleConflictRule {
        +validate(mahasiswa: Mahasiswa, course: Course, existing: List~Enrollment~) ValidationResult
    }

    %% Relationships
    User <|-- AcademicUser
    User <|-- Admin
    User <|-- CalonMahasiswa
    AcademicUser <|-- Mahasiswa
    AcademicUser <|-- Dosen

    ValidationRule <|.. MaxSKSValidationRule
    ValidationRule <|.. PrerequisiteValidationRule
    ValidationRule <|.. DuplicateEnrollmentRule
    ValidationRule <|.. ScheduleConflictRule

    Course "1" *-- "1..*" Schedule : memiliki jadwal
    Course "1" *-- "0..*" CoursePrerequisite : memiliki prasyarat
    Enrollment "1" *-- "0..1" Grade : menghasilkan nilai

    Dosen "1" o-- "0..*" Schedule : mengampu
    Dosen "1" o-- "0..*" Mahasiswa : membimbing (PA)
    KRSValidator "1" o-- "1..*" ValidationRule : menjalankan aturan

    Mahasiswa "1" -- "0..*" Enrollment : mengajukan
    Course "1" -- "0..*" Enrollment : diambil pada
    CoursePrerequisite "0..*" --> "1" Course : mensyaratkan
    User "1" -- "0..*" Payment : memiliki tagihan
    Admin "1" --> "0..*" Payment : memverifikasi
    Admin "1" --> "0..*" CalonMahasiswa : memverifikasi PMB

    SistemPMB "1" --> "1" UserFactory : mengonversi pendaftar
    SistemPMB "1" --> "1" PaymentService : membuat tagihan PMB
    SistemPMB "1" --> "1" NotificationService : mengirim notifikasi
    SistemPMB ..> CalonMahasiswa : memproses PMB
    PaymentService ..> Payment : mengelola tagihan
    KRSController "1" --> "1" KRSManager : mendelegasikan proses KRS
    KRSManager "1" --> "1" KRSValidator : mendelegasikan validasi
    KRSManager "1" --> "1" NotificationService : memberi tahu Dosen PA & Mhs
    KRSManager ..> Enrollment : mengelola
    KRSManager ..> Payment : mengecek status lunas
    KRSValidator ..> ValidationResult : mengembalikan
    ValidationRule ..> ValidationResult : menghasilkan
    PrerequisiteValidationRule ..> CoursePrerequisite : mengecek
    ScheduleConflictRule ..> Schedule : memeriksa bentrok
    UserFactory ..> User : membuat instance
    UserFactory ..> CalonMahasiswa : mengonversi
    Admin ..> UserFactory : menggunakan
```

---

## 3. Use Case Diagram Final (Kebutuhan Fungsional & Aktor)

Use Case Diagram (`diagrams/usecase-diagram.mmd`) memetakan interaksi 5 aktor (`Calon Mahasiswa`, `Mahasiswa`, `Dosen / Dosen PA`, `Admin Akademik`, dan `Sistem PMB`) terhadap seluruh proses bisnis utama. Relasi `<<include>>` menandai sub-proses wajib yang selalu dijalankan (seperti validasi prasyarat & SKS pada pengisian KRS), sedangkan `<<extend>>` menandai alur kondisional (seperti revisi berkas, penolakan KRS, dan pencetakan kartu ujian setelah pembayaran lunas & KRS disetujui).

```mermaid
flowchart LR
    CMHS(["👤 Calon Mahasiswa"])
    MHS(["👤 Mahasiswa"])
    DSN(["👤 Dosen / Dosen PA"])
    ADM(["👤 Admin Akademik"])
    PMB(["🖥️ Sistem PMB"])

    subgraph SIAKAD["Sistem Informasi Akademik (SEVIMA-Mini)"]
        UC_PMB(("Daftar Kuliah / PMB"))
        UC_VAL_BERKAS(("Validasi Kelengkapan Berkas"))
        UC_REVISI(("Revisi & Unggah Ulang Berkas"))
        UC_KONVERSI(("Konversi Akun Mahasiswa & NIM"))

        UC_PAY(("Pembayaran SPP / Pendaftaran"))
        UC_VERIF_PAY(("Verifikasi Status Pembayaran"))

        UC_KRS(("Isi / Pendaftaran KRS"))
        UC_VAL_KRS(("Validasi Prasyarat, SKS & Jadwal"))
        UC_APPROVE(("Approve KRS"))
        UC_TOLAK(("Tolak KRS & Catatan Revisi"))
        UC_JADWAL(("Kelola Jadwal Kuliah"))

        UC_NILAI(("Input Nilai Mahasiswa"))
        UC_TRANSKRIP(("Generate Transkrip"))
        UC_IPK(("Hitung Bobot & IPK"))
        UC_KARTU(("Cetak Kartu Ujian"))
    end

    CMHS --> UC_PMB
    CMHS --> UC_PAY
    PMB --> UC_PMB
    PMB --> UC_KONVERSI
    MHS --> UC_KRS
    MHS --> UC_PAY
    MHS --> UC_TRANSKRIP
    MHS --> UC_KARTU
    DSN --> UC_APPROVE
    DSN --> UC_NILAI
    ADM --> UC_JADWAL
    ADM --> UC_VERIF_PAY
    ADM --> UC_KONVERSI

    UC_PMB -. "<<include>>" .-> UC_VAL_BERKAS
    UC_PMB -. "<<include>>" .-> UC_PAY
    UC_KRS -. "<<include>>" .-> UC_VAL_KRS
    UC_KRS -. "<<include>>" .-> UC_VERIF_PAY
    UC_TRANSKRIP -. "<<include>>" .-> UC_IPK

    UC_REVISI -. "<<extend>>" .-> UC_PMB
    UC_TOLAK -. "<<extend>>" .-> UC_APPROVE
    UC_KARTU -. "<<extend>>" .-> UC_APPROVE
    UC_KARTU -. "<<extend>>" .-> UC_PAY
```

---

## 4. Sequence Diagram 1 — Proses Pendaftaran Mahasiswa Baru (PMB)

Sequence Diagram PMB (`diagrams/sequence-pmb.mmd`) memodelkan siklus pendaftaran secara menyeluruh beserta dua titik *error handling* utama:
1. **Validasi Berkas**: Jika dokumen tidak lengkap, sistem menolak transaksi dengan pesan revisi melalui `NotificationService`.
2. **Verifikasi Pembayaran**: Jika pembayaran gagal atau *expired*, `SistemPMB` membatalkan pendaftaran (`batalkanPendaftaran()`) agar tidak terjadi pendaftaran menggantung. Jika lunas (`PAID`), sistem memproses seleksi, mengonversi pendaftar via `UserFactory.konversiKeMahasiswa()`, dan menerbitkan NIM.

```mermaid
sequenceDiagram
    autonumber
    actor CalonMahasiswa
    participant SistemPMB
    participant PaymentService
    participant Database
    participant NotificationService

    CalonMahasiswa->>SistemPMB: daftarPMB(dataDiri, programStudiPilihan)
    CalonMahasiswa->>SistemPMB: uploadBerkas(dokumen)
    activate SistemPMB
    SistemPMB->>SistemPMB: validasiKelengkapanBerkas(calon)

    alt Berkas Tidak Lengkap / Tidak Valid
        SistemPMB->>NotificationService: kirimNotifikasi(calon, "Berkas tidak lengkap, silakan revisi")
        NotificationService-->>CalonMahasiswa: Email/Notifikasi Permintaan Revisi Berkas
        SistemPMB-->>CalonMahasiswa: Error 400: Kelengkapan berkas gagal, mohon unggah ulang
    else Berkas Lengkap & Valid
        SistemPMB->>Database: saveCalonMahasiswa(calon, status="MENUNGGU_BAYAR")
        Database-->>SistemPMB: calonSaved
        SistemPMB->>PaymentService: buatTagihan(calon, jumlah, "PMB")
        activate PaymentService
        PaymentService->>Database: savePayment(idTagihan, statusPembayaran="UNPAID")
        Database-->>PaymentService: paymentRecord
        PaymentService-->>SistemPMB: tagihanPMB (Payment)
        deactivate PaymentService
        SistemPMB-->>CalonMahasiswa: Tampilkan Invoice & Batas Waktu Pembayaran

        CalonMahasiswa->>PaymentService: prosesPembayaran(idTagihan, metode)
        activate PaymentService
        PaymentService->>PaymentService: verifikasiPembayaran(payment)

        alt Pembayaran Gagal / Expired
            PaymentService->>Database: updatePaymentStatus(idTagihan, "EXPIRED")
            PaymentService-->>SistemPMB: paymentFailed("EXPIRED")
            SistemPMB->>SistemPMB: batalkanPendaftaran(noPendaftaran)
            SistemPMB->>Database: updateStatusSeleksi(noPendaftaran, "DIBATALKAN")
            SistemPMB->>NotificationService: kirimNotifikasi(calon, "Pembayaran expired, pendaftaran dibatalkan")
            NotificationService-->>CalonMahasiswa: Notifikasi Pembatalan Pendaftaran
            SistemPMB-->>CalonMahasiswa: Status Pendaftaran: DIBATALKAN
        else Pembayaran Terverifikasi (PAID)
            PaymentService->>Database: updatePaymentStatus(idTagihan, "PAID")
            PaymentService-->>SistemPMB: paymentVerified(isLunas=true)
            deactivate PaymentService
            SistemPMB->>SistemPMB: prosesSeleksi(calon)
            SistemPMB->>SistemPMB: konversiKeMahasiswa(calon, nimBaru)
            Note right of SistemPMB: Delegasi ke UserFactory.konversiKeMahasiswa()
            SistemPMB->>Database: saveMahasiswa(mahasiswa, nimBaru)
            Database-->>SistemPMB: mahasiswaCreated
            SistemPMB->>Database: updateStatusSeleksi(noPendaftaran, "LULUS")
            SistemPMB->>NotificationService: kirimNotifikasi(mahasiswa, "Selamat! Akun & NIM aktif")
            NotificationService-->>CalonMahasiswa: Email/Notifikasi NIM & Kredensial Portal Akademik
            SistemPMB-->>CalonMahasiswa: Pendaftaran Selesai (Status: LULUS, NIM diterbitkan)
        end
    end
    deactivate SistemPMB
```

---

## 5. Sequence Diagram 2 — Validasi KRS dengan Pengecekan Prasyarat

Sequence Diagram KRS (`diagrams/sequence-krs.mmd`) menggambarkan orkestrasi pengajuan KRS oleh `KRSController` yang memanfaatkan **Strategy Pattern** (`KRSValidator`) untuk menjalankan empat aturan validasi (`PrerequisiteValidationRule`, `MaxSKSValidationRule`, `DuplicateEnrollmentRule`, `ScheduleConflictRule`).
- **Alternate Flow (Gagal Validasi)**: Jika salah satu aturan gagal, status `Enrollment` dipertahankan pada `Draft` dan pesan error spesifik dikembalikan ke `Mahasiswa`.
- **Happy Path & Approval Dosen PA**: Jika lulus semua aturan, status berubah menjadi `Pending Approval`, notifikasi dikirim ke `DosenPA`, dan `DosenPA` dapat menyetujui (`approveKRS`) atau menolak (`tolakKRS`) dengan alasan revisi.

```mermaid
sequenceDiagram
    autonumber
    actor Mahasiswa
    participant KRSController
    participant KRSValidator
    participant Database
    participant NotificationService
    actor DosenPA

    Mahasiswa->>KRSController: ajukanKRS(mahasiswa, course, semester)
    activate KRSController

    KRSController->>Database: getPaymentStatus(mahasiswa.idUser, semester)
    Database-->>KRSController: payment (isLunas)
    KRSController->>Database: getExistingEnrollments(mahasiswa.nim, semester)
    Database-->>KRSController: existingEnrollments
    KRSController->>Database: getRiwayatNilai(mahasiswa.nim)
    Database-->>KRSController: riwayatNilai (List~Grade~)
    KRSController->>Database: getCoursePrerequisitesAndSchedules(course.kode)
    Database-->>KRSController: prerequisites & schedules

    KRSController->>KRSValidator: validateAll(mahasiswa, course, existingEnrollments)
    activate KRSValidator
    Note over KRSValidator: Eksekusi berurutan Strategy Rules (ValidationRule)
    KRSValidator->>KRSValidator: PrerequisiteValidationRule.validate() -> isFulfilledBy(riwayatNilai)
    KRSValidator->>KRSValidator: MaxSKSValidationRule.validate() -> totalSKS <= 24
    KRSValidator->>KRSValidator: DuplicateEnrollmentRule.validate() -> cegah double enrollment
    KRSValidator->>KRSValidator: ScheduleConflictRule.validate() -> cekJadwalBentrok(schedules)
    KRSValidator-->>KRSController: validationResult (ValidationResult)
    deactivate KRSValidator

    alt Gagal Validasi (Prasyarat tidak terpenuhi / SKS > 24 / Double Enrollment / Jadwal Bentrok)
        KRSController->>Database: saveOrKeepDraft(enrollment, status="Draft")
        Database-->>KRSController: draftSaved
        KRSController-->>Mahasiswa: Error 422: validationResult.getMessage() (Status tetap Draft)
    else Lulus Seluruh Validasi (validationResult.isValid() == true)
        KRSController->>Database: saveEnrollment(mahasiswa, course, status="Pending Approval")
        Database-->>KRSController: enrollmentSaved
        KRSController->>NotificationService: kirimNotifikasi(dosenPA, "Pengajuan KRS menunggu approval")
        NotificationService-->>DosenPA: Notifikasi Pengajuan KRS Baru
        KRSController-->>Mahasiswa: Berhasil Submit KRS (Status: Pending Approval)

        DosenPA->>KRSController: reviewKRS(enrollment)
        alt Dosen PA Menyetujui KRS
            DosenPA->>KRSController: approveKRS(dosenPA, enrollment)
            KRSController->>Database: updateEnrollmentStatus(idEnrollment, "Approved")
            KRSController->>NotificationService: kirimNotifikasi(mahasiswa, "KRS telah disetujui Dosen PA")
            NotificationService-->>Mahasiswa: Notifikasi KRS Disetujui
        else Dosen PA Menolak KRS
            DosenPA->>KRSController: tolakKRS(dosenPA, enrollment, alasan)
            KRSController->>Database: updateEnrollmentStatus(idEnrollment, "Rejected")
            KRSController->>NotificationService: kirimNotifikasi(mahasiswa, "KRS ditolak: " + alasan)
            NotificationService-->>Mahasiswa: Notifikasi Penolakan & Alasan Revisi
        end
    end
    deactivate KRSController
```
