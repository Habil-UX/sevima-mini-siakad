# AI Usage Log & OPAR Reflection (AI-First Development Charter)

Dokumen ini merupakan log resmi penggunaan AI selama perancangan arsitektur **SEVIMA-Mini** (Minggu 1 & Minggu 2) sesuai **AI-First Development Charter**, mencakup tabel pelacakan mingguan, tautan commit, perbandingan revisi manual, dan refleksi **OPAR (Observe, Plan, Act, Reflect)**.

---

## 1. Weekly AI Usage Log Table

| Week | Feature / Deliverable | AI Tool | Key Prompt (Ringkasan) | Commit Reference | Manual Validation & Revision |
| :-: | :--- | :--- | :--- | :--- | :--- |
| **W1** | Domain Analysis & Repo Setup | Gemini / Antigravity | Analisis domain 5 modul akademik (PMB, KRS, Jadwal, Nilai, Pembayaran) | `d90b2d2` | Penyesuaian batas tanggung jawab tiap modul dan matriks relasi entitas inti di `README.md`. |
| **W1** | Class Diagram Initial (`v1`) | Gemini / Antigravity | Generate Mermaid Class Diagram: `User` abstract, 4 subclass, 5 class inti, visibility & kardinalitas | `429282c` | Ditemukan pelanggaran LSP (`CalonMahasiswa` mewarisi akses portal), God Object pada `Mahasiswa` (11 method), self-reference `Course`, dan relasi ganda `Mahasiswa–Course`. |
| **W1** | Class Diagram Refactor (`v2`) | Gemini / Antigravity | Audit SOLID (SRP, LSP, OCP, DIP) & refactor validasi KRS ke Strategy Pattern + Factory Pattern | `06c963e` | Penambahan `AcademicUser`, `CoursePrerequisite`, `UserFactory`, `KRSManager`, `KRSValidator`, `ValidationRule` (4 concrete rules), seluruh class ≤ 4 method. |
| **W1** | Prompt Log & ADR | Gemini / Antigravity | Susun daftar prompt, perbandingan `v1` vs `v2`, dan ADR 1 halaman | `ec10d5f` | Verifikasi kesesuaian reasoning Composition vs Aggregation dan trade-off performa query. |
| **W2** | Use Case Diagram (`v1` → Final) | Gemini / Antigravity | Generate Use Case Diagram 5 aktor dengan relasi `«include»` & `«extend»` | `649a259` | Pemisahan aktor `Calon Mahasiswa` vs `Sistem PMB`, penambahan `Revisi Berkas`, `Tolak KRS`, dan perbaikan guillemets `«include»`/`«extend»`. |
| **W2** | Sequence Diagram PMB & KRS | Gemini / Antigravity | Generate Sequence PMB & Validasi KRS dengan *alternate flow* (`alt/else`), `loop`, dan async notification | `64b7c9e`, `d2b124a` | Penambahan 4 cabang `alt` terpisah pada KRS, `loop` pengecekan prasyarat per mata kuliah, serta panah async (`-)`) untuk `NotificationService`. |
| **W2** | Cross-Diagram Sync & Observer Pattern | Gemini / Antigravity | Sinkronisasi method Sequence ↔ Class Diagram + penambahan Observer Pattern (`KRSObserver`) & `NotificationChannel` (DIP) | `7ce84f7`, `ef93b21` | Penambahan `SistemPMB`, `PaymentService`, `KRSController`, `KRSObserver`, `NotificationChannel`, `EmailChannel`, serta penyelarasan `cekJadwalBentrok()` & `konversiKeMahasiswa()`. |
| **W3** | Modul PMB (FastAPI, Alembic, NIM Generator, Pytest) | Gemini / Antigravity | Implementasi model SQLAlchemy, migrasi Alembic + rollback, `generate_nim` thread-safe & idempotent, REST API `/api/pmb`, dan unit test pytest | Minggu 3 commits | Penambahan custom `RequestValidationError` handler (HTTP 400), perbaikan transaksi SQLite tanpa raw `BEGIN IMMEDIATE`, dan isolasi fixture `StaticPool` (18/18 passed, 90% coverage). |

> Salinan lengkap 9 prompt tersimpan di [minggu-1-prompts.md](minggu-1-prompts.md) dan [minggu-2-prompts.md](minggu-2-prompts.md). Analisis perbandingan terperinci juga terdokumentasi di [docs/ai-usage-log.md](../docs/ai-usage-log.md).

---

## 2. Catatan OPAR (Observe, Plan, Act, Reflect)

### Minggu 1 — Eksplorasi Domain, Class Diagram & Audit SOLID
- **Observe**: Output Class Diagram awal dari AI (`v1`) cepat menghasilkan struktur dasar, tetapi mengandung kesalahan klasik OOAD: pewarisan datar (`CalonMahasiswa` mewarisi kontrak portal akademik), *God Object* pada `Mahasiswa` (11 method), relasi redundan `Mahasiswa -- Course`, serta *self-reference* `Course` yang berisiko siklik.
- **Plan**: Merancang iterasi prompt audit SOLID untuk memisahkan hierarki pengguna (`AcademicUser`), mengekstrak aturan validasi KRS menggunakan **Strategy Pattern** (`ValidationRule`), memisahkan prasyarat ke `CoursePrerequisite`, dan memusatkan pembuatan akun melalui **Factory Pattern** (`UserFactory`).
- **Act**: Melakukan refactoring ke `diagrams/class-diagram.mmd`, memverifikasi tidak ada class dengan >4 method, menulis ADR-001, dan mencatat perubahan melalui 4 commit incremental.
- **Reflect**: AI sangat efektif sebagai akselerator draf arsitektur, tetapi validasi manual terhadap prinsip SOLID (khususnya LSP, SRP, dan DIP) mutlak diperlukan agar desain tidak rapuh saat masuk fase implementasi kode.

### Minggu 2 — Use Case, Sequence Diagram, Observer Pattern & Sinkronisasi
- **Observe**: Draf awal Use Case dan Sequence Diagram dari AI cenderung hanya berfokus pada *happy path* dan memunculkan nama service/method baru (`SistemPMB`, `PaymentService`, `KRSController`, `cekJadwalBentrok()`) yang belum seluruhnya sinkron dengan Class Diagram Minggu 1.
- **Plan**: Melengkapi *alternate flow* (`alt/else`) untuk skenario gagal pada PMB dan KRS (4 cabang validasi + `loop` prasyarat), menambahkan **Observer Pattern** (`KRSObserver`) dan abstraksi `NotificationChannel` (DIP), serta menyinkronkan seluruh nama method lintas diagram sebelum mengekspor PDF final.
- **Act**: Memperbarui `usecase-diagram.mmd`, `sequence-pmb.mmd`, `sequence-krs.mmd`, dan `class-diagram.mmd`, merender serta memverifikasi visual `ADR-architecture-decisions.pdf` dan `Final-UML-diagram.pdf`, lalu melakukan incremental commits yang diberi tag `AI-assisted`.
- **Reflect**: Pemeriksaan lintas diagram (*cross-diagram traceability*) dan inspeksi visual PDF membantu menemukan cacat halus (seperti tag `<<include>>` yang terpotong sebagai HTML tag dan ketidaksinkronan method) sebelum tahap coding Minggu 3 dimulai.

### Minggu 3 — Implementasi Backend Modul PMB (FastAPI & Pytest)
- **Observe**: Saat menerjemahkan desain UML ke FastAPI + SQLAlchemy, ditemukan dua detail penting: default status validasi Pydantic adalah `422` (bukan `400`), dan penggunaan raw `BEGIN IMMEDIATE` serta `lifespan` pada `TestClient` dapat bentrok dengan sesi transaksi SQLite test.
- **Plan**: Menerapkan *custom validation exception handler* (HTTP `400`), memisahkan logika bisnis ke `PMBService` dan `nim_generator.py` dengan mekanisme locking + retry `IntegrityError`, serta mengisolasi fixture `pytest` dengan `StaticPool`.
- **Act**: Membangun model, migrasi Alembic (`upgrade` & `downgrade` teruji), 4 endpoint `/api/pmb`, dan 18 unit test yang seluruhnya lulus dalam 1.68s dengan **90% coverage**.
- **Reflect**: Memisahkan lapisan *schema*, *service*, *router*, dan *model* sesuai desain SOLID Minggu 1–2 membuat kode mudah diuji dan perubahan perilaku error handling cukup dilakukan di satu titik tanpa merusak modul lain.
