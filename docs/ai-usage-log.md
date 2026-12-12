# AI Usage Log & Analisis Revisi Desain (Minggu 1 & Minggu 2)

Dokumen ini mencatat pemanfaatan AI LLM selama fase perancangan sistem informasi akademik **SEVIMA-Mini** (Minggu 1 dan Minggu 2), daftar 7 prompt terbaik yang digunakan, perbandingan antara output awal AI dan hasil revisi manual/refactoring, serta justifikasi teknis setiap perubahan.

---

## 1. Daftar 7 Prompt Terbaik (Gabungan Minggu 1 & Minggu 2)

Salinan lengkap seluruh prompt tersimpan di [minggu-1-prompts.md](../prompts/minggu-1-prompts.md) dan [minggu-2-prompts.md](../prompts/minggu-2-prompts.md).

| No | Minggu | Fokus Prompt Terbaik | Artefak yang Dihasilkan |
| :-: | :-: | :--- | :--- |
| 1 | M1 | **Analisis Domain 5 Modul** — Pemetaan entitas, atribut, dan batas modul PMB, KRS, Jadwal, Nilai, Pembayaran | `README.md` |
| 2 | M1 | **Generasi Class Diagram Baseline (`v1`)** — Hierarki `User`, 5 class inti, visibility modifier, dan kardinalitas | `diagrams/class-diagram-v1.mmd` |
| 3 | M1 | **Audit SOLID & Anti-Pattern** — Deteksi pelanggaran LSP, SRP, DIP, God Object (>10 method), dan circular dependency | Temuan Audit M1 |
| 4 | M1 | **Refactoring Strategy & Factory Pattern (`v2`)** — Ekstraksi `ValidationRule`, `KRSValidator`, `AcademicUser`, `CoursePrerequisite`, dan `UserFactory` | `diagrams/class-diagram.mmd` |
| 5 | M2 | **Use Case Diagram dengan `<<include>>` & `<<extend>>`** — Pemetaan 5 aktor dan alur kondisional (revisi berkas, tolak KRS, cetak kartu ujian) | `diagrams/usecase-diagram-v1.mmd`, `diagrams/usecase-diagram.mmd` |
| 6 | M2 | **Sequence Diagram PMB & KRS dengan `alt/else`** — Skenario *happy path* dan *error handling* (berkas tidak lengkap, pembayaran expired, gagal validasi KRS, penolakan Dosen PA) | `diagrams/sequence-pmb.mmd`, `diagrams/sequence-krs.mmd` |
| 7 | M2 | **Audit Sinkronisasi Cross-Diagram** — Penyelarasan partisipan & method Sequence Diagram ke Class Diagram (`SistemPMB`, `PaymentService`, `NotificationService`, `KRSController`, `cekJadwalBentrok()`, `konversiKeMahasiswa()`) | `diagrams/class-diagram.mmd` (v2.1), `docs/Final-UML-diagram.md` |

---

## 2. Perbandingan Hasil Awal AI vs Revisi Final

### A. Minggu 1 — Class Diagram (`v1` vs `v2`)

| Aspek Desain | Hasil Awal AI (`class-diagram-v1.mmd`) | Revisi Final (`class-diagram.mmd`) | Status Audit |
| :--- | :--- | :--- | :---: |
| **Hierarki `User` & `CalonMahasiswa`** | `CalonMahasiswa` mewarisi langsung `User` termasuk `aksesPortalAkademik()`. | Ditambahkan `AcademicUser` (induk `Mahasiswa` & `Dosen`); `User` hanya berisi identitas & autentikasi dasar. | **Diperbaiki (LSP)** |
| **Ukuran Class / God Object** | `Mahasiswa` memiliki **11 method** lintas domain. | `Mahasiswa` dirampingkan menjadi **4 method**; orkestrasi dipindah ke `KRSManager`. Seluruh class ≤ 4 method. | **Diperbaiki (SRP)** |
| **Logika Validasi KRS** | Tertanam langsung di `Mahasiswa` & `Enrollment`. | Diekstrak ke **Strategy Pattern** (`KRSValidator` + interface `ValidationRule` + 4 concrete rules + `ValidationResult`). | **Diperbaiki (SRP, OCP, DIP)** |
| **Relasi `Mahasiswa` – `Course`** | Relasi redundan `Mahasiswa -- Course` di samping `Enrollment`. | Relasi langsung dihapus; satu pintu melalui kelas asosiatif `Enrollment`. | **Diperbaiki (Kardinalitas)** |
| **Relasi Prasyarat `Course`** | Self-reference `Course --> Course` tanpa metadata nilai minimal. | Diekstrak menjadi `CoursePrerequisite` (Composition dari `Course`) dengan `minNilaiHuruf`. | **Diperbaiki (Acyclic)** |
| **Konversi PMB & Tagihan** | `Admin` langsung mengonstruksi `Mahasiswa`; relasi `Payment` terduplikasi. | Ditambahkan `UserFactory` (**Factory Pattern**) dan relasi polimorfik `User (1) -- (0..*) Payment`. | **Diperbaiki (DIP & DRY)** |

### B. Minggu 2 — Use Case, Sequence Diagram & Sinkronisasi (`v1` vs Final)

| Aspek Desain | Hasil Awal AI (Draft M2) | Revisi Final (M2 Sinkron) | Status Audit |
| :--- | :--- | :--- | :---: |
| **Aktor & Alur Use Case** | `usecase-diagram-v1.mmd` hanya memuat 4 aktor tanpa memisahkan `Calon Mahasiswa`, serta belum memodelkan alur gagal (`Revisi Berkas`, `Tolak KRS`). | `usecase-diagram.mmd` memisahkan `Calon Mahasiswa` vs `Sistem PMB`, serta melengkapi relasi `<<include>>` (`Validasi Berkas`, `Verifikasi Pembayaran`, `Hitung IPK`) dan `<<extend>>` (`Revisi Berkas`, `Tolak KRS`, `Cetak Kartu Ujian`). | **Disempurnakan** |
| **Error Handling Sequence Diagram** | Draf awal sequence cenderung hanya menampilkan *happy path* (langsung sukses daftar/submit KRS). | Kedua sequence (`sequence-pmb.mmd` & `sequence-krs.mmd`) dilengkapi blok `alt / else` eksplisit: berkas tidak lengkap (HTTP 400), pembayaran expired/batal, gagal validasi KRS (HTTP 422, status tetap `Draft`), dan penolakan oleh `DosenPA`. | **Diperbaiki (Alternate Flow)** |
| **Sinkronisasi Method Antar Diagram** | Partisipan & method di Sequence Diagram (`SistemPMB`, `PaymentService`, `NotificationService`, `KRSController`, `cekJadwalBentrok()`, `konversiKeMahasiswa()`) belum seluruhnya ada di Class Diagram M1. | `class-diagram.mmd` diperbarui ke v2.1: menambahkan layer service/controller yang kohesif (`SistemPMB`, `PaymentService`, `NotificationService`, `KRSController`) dan menyeragamkan nama method `Schedule.cekJadwalBentrok()` serta `UserFactory.konversiKeMahasiswa()`. | **100% Sinkron** |

---

## 3. Penjelasan Teknis Mengapa Revisi Diperlukan

1. **Penegakan LSP pada Hierarki Pengguna**: `CalonMahasiswa` belum berstatus mahasiswa aktif sehingga tidak boleh mewarisi kontrak `aksesPortalAkademik()`. Pemisahan `AcademicUser` mencegah pelanggaran *Liskov Substitution Principle*.
2. **Eliminasi God Object & Penegakan SRP/OCP/DIP**: Memecah 11 method pada `Mahasiswa` dan mengekstrak validasi KRS ke Strategy Pattern (`ValidationRule`) membuat penambahan aturan akademik baru tidak memodifikasi kode inti dan mudah diuji secara unit.
3. **Kelengkapan *Alternate Flow* pada Sequence Diagram**: Dalam sistem produksi, kegagalan berkas PMB, tagihan kadaluarsa, atau pelanggaran aturan KRS (prasyarat, SKS > 24, double enrollment, jadwal bentrok) adalah skenario harian yang wajib memiliki jalur pemulihan (*status `Draft`*, notifikasi revisi, atau pembatalan transaksi) agar tidak menghasilkan data korup (*orphan state*).
4. **Traceability & Sinkronisasi Cross-Diagram**: Setiap panggilan pesan (*message call*) pada Sequence Diagram harus dapat dipetakan secara langsung ke method pada Class Diagram. Tanpa sinkronisasi (`SistemPMB`, `PaymentService`, `NotificationService`, `KRSController`, `cekJadwalBentrok()`, `konversiKeMahasiswa()`), implementasi kode pada Minggu 3–16 akan mengalami ketidaksesuaian kontrak antar modul.

---

## 4. Minggu 3 — Implementasi Modul PMB (FastAPI, SQLAlchemy, Alembic & Pytest)

Salinan lengkap prompt Minggu 3 tersimpan di [prompts/minggu-3-prompts.md](../prompts/minggu-3-prompts.md).

### Perbandingan Kode Awal AI vs Perbaikan Manual (Minggu 3)

| Aspek Implementasi | Output Awal AI | Perbaikan Manual / Refactoring | Alasan Teknis |
| :--- | :--- | :--- | :--- |
| **HTTP Status Validasi Input (`422` vs `400`)** | FastAPI + Pydantic secara default mengembalikan `422 Unprocessable Entity` ketika format email atau nomor telepon Indonesia gagal validasi. | Menambahkan custom `@app.exception_handler(RequestValidationError)` di `app/main.py` untuk mengembalikan `400 Bad Request` dengan daftar field error terstruktur. | Memenuhi spesifikasi kontrak API dan test case (`test_invalid_phone_format` & `test_invalid_email_format` mengharapkan `400`). |
| **Locking & Idempotency `generate_nim()`** | Implementasi awal menyisipkan raw SQL `BEGIN IMMEDIATE` di dalam session SQLAlchemy yang sudah memiliki transaksi aktif, rawan bentrok transaksi pada SQLite. | Menggunakan `threading.Lock()` in-process + `SELECT ... WITH FOR UPDATE` untuk PostgreSQL/MySQL, transaksi standar SQLAlchemy untuk SQLite, retry dengan `db.rollback()` pada `IntegrityError`, serta pengecekan idempotent (`status == approved and nim`). | Menjamin *thread-safety*, mencegah NIM ganda saat *concurrent approval*, sekaligus menjaga kompatibilitas penuh dengan sesi transaksi SQLAlchemy. |
| **Isolasi Fixture Database `pytest`** | Menggunakan `with TestClient(app)` secara langsung memicu event `lifespan` yang menyentuh file `pmb.db` produksi dan berisiko menimbulkan lock. | Menggunakan `sqlite:///:memory:` dengan `StaticPool`, override dependency `get_db`, `TestClient(app)` yang ditutup eksplisit di `finally`, serta `db.close()` + `drop_all()` per test. | Memastikan setiap unit test berjalan cepat (1.68s untuk 18 test), deterministik, terisolasi 100%, dan mencapai **90% test coverage**. |
