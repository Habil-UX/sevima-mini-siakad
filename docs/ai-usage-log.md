# AI Usage Log & Analisis Revisi Desain (Minggu 1)

Dokumen ini mencatat pemanfaatan AI LLM selama fase perancangan sistem informasi akademik **SEVIMA-Mini** (Minggu 1), perbandingan antara output awal (`v1`) dan hasil refactoring final (`v2`), serta justifikasi teknis setiap perubahan.

---

## 1. Ringkasan Prompt yang Digunakan

Salinan lengkap seluruh prompt tersimpan di [minggu-1-prompts.md](../prompts/minggu-1-prompts.md). Ringkasan eksekusi prompt:

| No | Tahap | Fokus Prompt | Output / Artefak |
| :-: | :--- | :--- | :--- |
| 1 | Analisis Domain | Identifikasi entitas, atribut kunci, dan relasi 5 modul (PMB, KRS, Jadwal, Nilai, Pembayaran) | `README.md` |
| 2 | Generasi Awal | Pembuatan Class Diagram UML baseline dalam format Mermaid dengan visibility & kardinalitas | `diagrams/class-diagram-v1.mmd` |
| 3 | Audit SOLID | Deteksi pelanggaran LSP, SRP, DIP, God Object (>10 method), dan circular dependency | Daftar temuan audit (bagian 2 & 3 di bawah) |
| 4 | Refactoring v2 | Pemisahan `AcademicUser`, `CoursePrerequisite`, `UserFactory`, serta Strategy Pattern validasi KRS | `diagrams/class-diagram.mmd` |
| 5 | Dokumentasi ADR | Penyusunan keputusan arsitektur, rasional relasi, design pattern, dan trade-off | `docs/ADR-architecture-decisions.md` |

---

## 2. Perbandingan Hasil Awal (`v1`) vs Revisi Final (`v2`)

| Aspek Desain | Hasil Awal AI (`diagrams/class-diagram-v1.mmd`) | Revisi Final (`diagrams/class-diagram.mmd`) | Status Audit |
| :--- | :--- | :--- | :---: |
| **Hierarki `User` & `CalonMahasiswa`** | `Mahasiswa`, `Dosen`, `Admin`, dan `CalonMahasiswa` mewarisi langsung `User` yang memiliki method `aksesPortalAkademik()`. | Ditambahkan abstract class `AcademicUser` (induk `Mahasiswa` & `Dosen`). `User` hanya berisi identitas & autentikasi dasar; `CalonMahasiswa` dan `Admin` mewarisi `User` secara bersih tanpa tumpang tindih. | **Diperbaiki (LSP)** |
| **Ukuran Class / God Object** | `Mahasiswa` memiliki **11 method** (mencampur data profil, pengajuan KRS, 4 method validasi KRS, pembayaran, transkrip, hingga cetak kartu ujian). | `Mahasiswa` dirampingkan menjadi **4 method** fokus pada state/query mahasiswa. Orkes transaksi KRS dipindahkan ke `KRSManager` (4 method). Seluruh class memiliki ≤ 4 method. | **Diperbaiki (SRP)** |
| **Logika Validasi KRS** | Validasi SKS maks 24, cek prasyarat, double enrollment, dan jadwal bentrok tertanam langsung di `Mahasiswa` & `Enrollment`. | Diekstrak menggunakan **Strategy Pattern**: `KRSValidator` bergantung pada interface `ValidationRule` dengan 4 implementasi konkret (`MaxSKSValidationRule`, `PrerequisiteValidationRule`, `DuplicateEnrollmentRule`, `ScheduleConflictRule`) + `ValidationResult`. | **Diperbaiki (SRP, OCP, DIP)** |
| **Relasi `Mahasiswa` – `Course`** | Terdapat relasi redundan `Mahasiswa "0..*" -- "0..*" Course` sekaligus melalui `Enrollment`, membentuk segitiga relasi yang membingungkan. | Relasi langsung `Mahasiswa -- Course` dihapus. Hubungan many-to-many dipecah secara eksplisit dan satu pintu melalui kelas asosiatif `Enrollment`. | **Diperbaiki (Kardinalitas)** |
| **Relasi Prasyarat `Course`** | `Course` menyimpan `List~Course~ prasyarat` dan self-reference `Course --> Course` tanpa metadata nilai minimum dan rawan circular dependency. | Dibuat entitas eksplisit `CoursePrerequisite` (Composition dari `Course`) yang menyimpan `minNilaiHuruf` dan `isWajib`, lalu mereferensikan `Course` prasyarat secara terarah. | **Diperbaiki (Acyclic)** |
| **Konversi PMB & Pembuatan User** | `Admin.verifikasiPMB(calon)` mengembalikan objek `Mahasiswa` secara langsung (*tight coupling* pada konstruktor). | Diperkenalkan `UserFactory` (**Factory Pattern**) untuk menangani instansiasi `User` dan konversi `CalonMahasiswa` → `Mahasiswa`. | **Diperbaiki (DIP / Coupling)** |
| **Relasi Pembayaran (`Payment`)** | Terduplikasi menjadi dua asosiasi terpisah (`Mahasiswa -- Payment` dan `CalonMahasiswa -- Payment`). | Disatukan secara polimorfik menjadi `User "1" -- "0..*" Payment`, menyederhanakan modul tagihan PMB dan UKT tanpa duplikasi kode. | **Diperbaiki (DRY / Polymorphism)** |

---

## 3. Penjelasan Teknis Mengapa Revisi Diperlukan

### 3.1. Pelanggaran Liskov Substitution Principle (LSP) pada `CalonMahasiswa`
Pada `v1`, method `aksesPortalAkademik()` didefinisikan di base class `User`. Secara domain bisnis, `CalonMahasiswa` belum berstatus sivitas akademika dan tidak berhak mengakses portal KRS/nilai. Jika dipaksakan mewarisi method tersebut (lalu melempar `UnsupportedOperationException`), maka LSP dilanggar. Dengan memperkenalkan layer abstrak `AcademicUser`, hanya `Mahasiswa` dan `Dosen` yang memiliki kontrak portal akademik, sementara `User` murni menyimpan identitas autentikasi.

### 3.2. Eliminasi God Object & Penerapan Single Responsibility Principle (SRP)
Pada `v1`, `Mahasiswa` menampung 11 method lintas domain (akademik, validasi aturan KRS, finansial, dan pelaporan). Perubahan pada satu aturan bisnis (misalnya batas SKS untuk mahasiswa ber-IPK tinggi atau aturan cuti) akan memaksa modifikasi class `Mahasiswa`. Pemisahan `KRSManager` (orkestrasi) dan `KRSValidator` (eksekusi aturan) memastikan setiap class hanya memiliki **satu alasan untuk berubah**.

### 3.3. Penerapan Dependency Inversion Principle (DIP) & Open/Closed Principle (OCP)
Dengan **Strategy Pattern**, modul tingkat tinggi (`KRSManager` dan `KRSValidator`) tidak bergantung pada detail logika validasi konkret, melainkan pada abstraksi `ValidationRule`. Apabila di kemudian hari kampus menambahkan aturan baru (misalnya `TuitionPaidRule` atau `QuotaAvailabilityRule`), tim cukup membuat class baru yang mengimplementasikan `ValidationRule` dan mendaftarkannya ke `KRSValidator` tanpa mengubah kode yang sudah ada (*open for extension, closed for modification*).

### 3.4. Penghapusan Circular Dependency & Pemodelan Prasyarat yang Akurat
Menghapus relasi langsung `Mahasiswa -- Course` mencegah inkonsistensi data antara daftar mata kuliah mahasiswa dengan catatan `Enrollment`. Sementara itu, memisahkan `CoursePrerequisite` sebagai class tersendiri memungkinkan penyimpanan syarat nilai minimal (misalnya minimal nilai `C` untuk mengambil mata kuliah lanjutan) serta mempermudah deteksi graf siklik (*directed acyclic graph check*) pada saat administrasi kurikulum.

### 3.5. Pemisahan Pembuatan Objek dengan Factory Pattern (`UserFactory`)
Pada `v1`, `Admin` bertanggung jawab sekaligus memverifikasi dokumen PMB dan mengonstruksi objek `Mahasiswa`. Dengan mendelegasikan proses instansiasi dan transisi status `CalonMahasiswa` → `Mahasiswa` ke `UserFactory`, proses pembuatan NIM dan inisialisasi atribut default mahasiswa terpusat di satu tempat dan lebih mudah diuji secara terisolasi.
