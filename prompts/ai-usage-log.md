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
| **W3** | Modul PMB (FastAPI, Alembic, Skema 3 Tabel) | Gemini / Antigravity | Implementasi model SQLAlchemy 3 tabel (`program_studi`, `jalur_masuk`, `calon_mahasiswa`), migrasi Alembic + rollback, dan `POST /api/pmb/register` | `c8ec5c4`..`2ae90ad` | Penambahan custom `RequestValidationError` handler (HTTP 400), `create_constraint=True`, `.gitignore`, dan isolasi fixture `StaticPool`. |
| **W4** | DB-Locked NIM (`nim_counter`), Reject State Machine & Pytest Gate 80% | Gemini / Antigravity | Refactor `generate_nim` ke tabel `nim_counter` + `FOR UPDATE` + `db.flush()`, tambah `PUT /reject/{id}`, Swagger `responses`, dan `PR_TEMPLATE.md` | `c2afb14`..`75d7fc8` | Menghapus `threading.Lock` Python, menegakkan `409 Conflict` pada terminal state, dan memverifikasi pendaftar ke-2 tetap mendapat `-0002` (20/20 passed, 89.92% coverage). |
| **W5** | Modul KRS (Skema 4 Tabel + `skala_nilai`, Chain of Responsibility, `KRSManager`, `EXPLAIN` Indexing) | Gemini / Antigravity | Implementasi model & migrasi Alembic KRS, 4 validator (Duplicate, SKS ≤ 24, Prerequisite `NOT EXISTS`, Conflict interval intersection), `KRSManager` + thin endpoints `/api/krs` | `58de45e`..`fa4849d` | Verifikasi manual AI Code Review Checklist: arah `primaryjoin`/`secondaryjoin` prasyarat, bobot numerik `skala_nilai` (bukan string `'B' < 'C'`), kelas *back-to-back* tidak bentrok (`<`), tepat 24 SKS lulus, dan bukti `EXPLAIN QUERY PLAN` nol full table scan. |
| **W6** | State Machine KRS, Transaksi ACID, Optimistic Locking, Hypothesis 1000x & Bonus CSP Recommender | Gemini / Antigravity | Transition Table 4 state, `version_id_col`, `submit_krs`/`approve_krs`/`revise_krs` atomik (`KRSAuditLog` + `KRSNotification`), 28 uji transisi ilegal, Hypothesis 1000x + independent oracle, dan CSP Recommender | `22fe857`..`4b39c21` | Memastikan `dosen_pa_id` ownership check (`403`), menyentuh `krs.updated_at` saat `krs_detail` berubah agar `version` naik, serta menulis Hypothesis test dengan *safety + soundness* & *independent slot-set oracle*. |
| **W7** | Modul Jadwal & Ruangan (4 Model, 3D Conflict Detector Naive + Sweep-Line, `SchedulingService`, 2 Hypothesis Tests) | Gemini / Antigravity | Model `Ruangan`/`Dosen`/`Kelas`/`Jadwal` + `krs_detail.kelas_id`, detektor bentrok 3D (naive + sweep-line), `SchedulingService` (lock `Ruangan`→`Dosen`, capacity check), 4 endpoint `/api/schedules`, & benchmark 600 jadwal | Minggu 7 commits | Mencegah 5 bug klasik AI (`<=` vs `<`, string vs `time`, lupa cek `hari`, duplikasi `(A,B)/(B,A)`, dan `time_overlap`), menamai FK Alembic SQLite (`fk_krs_detail_kelas_id`), serta menunda Interval Tree berdasarkan benchmark 2.68 ms (7.1x speedup) di ADR-005. |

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

### Minggu 4 — Database Locking (`nim_counter`), State Machine & Quality Gate
- **Observe**: Implementasi awal `generate_nim()` menggunakan `threading.Lock` Python yang tidak melindungi lingkungan multi-worker/multi-process, serta belum memiliki endpoint `reject` untuk melengkapi transisi enum `rejected`.
- **Plan**: Memindahkan locking ke database melalui tabel `nim_counter(tahun, kode_prodi, last_number)` dengan `SELECT ... FOR UPDATE` dan `db.flush()` dalam satu transaksi atomik, menambahkan `PUT /api/pmb/reject/{id}` dengan `409 Conflict`, serta melengkapi `PR_TEMPLATE.md`.
- **Act**: Membuat migrasi Alembic `nim_counter` (lulus `upgrade`/`downgrade`), memperbarui `nim_generator.py` & `pmb_service.py`, dan memperluas test hingga 20 case (`--cov-fail-under=80` lulus di 89.92%).
- **Reflect**: SQLite in-memory sangat cepat untuk CI/unit test, tetapi tidak menguji *row-level locking* MySQL InnoDB secara nyata; keterbatasan ini didokumentasikan secara transparan di ADR-002 dan `PR_TEMPLATE.md` sebagai bahan verifikasi manual & persiapan Viva.

### Minggu 5 — Modul KRS: Fondasi Skema, Chain of Responsibility & Optimasi Index
- **Observe**: Aturan bisnis KRS memiliki beberapa jebakan klasik bila menerima kode AI mentah: perbandingan nilai string (`'B' < 'C'`), deteksi jadwal bentrok yang hanya mengecek jam mulai sama, tertukarnya `primaryjoin`/`secondaryjoin` pada relasi *self-referencing* `prasyarat`, serta *full table scan* pada `krs_detail` dan `prerequisite`.
- **Plan**: Memisahkan `skala_nilai` (bobot numerik ≥ 2.0), menggunakan rumus *interval intersection* (`<`) agar kelas *back-to-back* lulus, menerapkan Chain of Responsibility (`Duplicate` → `SKS` → `Prerequisite` → `Conflict`) dengan *fail-fast* pada `add_course` dan *collect-all* pada `validate_krs`, serta membuktikan efektivitas composite index lewat `EXPLAIN QUERY PLAN`.
- **Act**: Membangun model & migrasi Alembic KRS (`ad0980657780`), `krs_validators.py`, `krs_manager.py`, router `/api/krs`, ADR-003, serta 7 suite test baru di `tests/test_krs.py`.
- **Reflect**: Memisahkan validasi menjadi chain yang diinjeksikan lewat constructor `KRSManager` membuat kode memenuhi Open/Closed Principle dan siap dilanjutkan ke State Machine & Hypothesis Property-Based Testing di Minggu 6.

### Minggu 6 — State Machine KRS, ACID Transactions & Property-Based Testing
- **Observe**: Tanpa sinkronisasi lock dan versi, mahasiswa di tab lain dapat menyisipkan mata kuliah tepat saat KRS sedang disubmit/disetujui, dan pengujian berbasis contoh saja berisiko melewatkan *edge case* kombinasi SKS atau jadwal acak.
- **Plan**: Menerapkan Transition Table terenkapsulasi (`check_transition`/`transition`), mengunci baris `krs` pada semua method mutasi (`with_for_update()`), menambahkan kolom `version` (`version_id_col`) + sentuh `updated_at` saat `krs_detail` berubah, menyimpan notifikasi sebagai baris DB dalam satu transaksi atomik, serta menguji dengan 28 transisi ilegal *exhaustive* dan 1.000 kombinasi acak Hypothesis.
- **Act**: Membangun `krs_exceptions.py`, memperbarui `krs.py` + migrasi Alembic (`080ccda05535`), melengkapi `submit_krs`/`approve_krs`/`revise_krs` + bonus CSP `krs_recommender.py`, serta menambahkan `test_krs_state_machine.py` dan `test_krs_properties.py`.
- **Reflect**: Menggabungkan *pessimistic locking* (`FOR UPDATE`), *optimistic locking* (`version`), *independent oracle* pada Hypothesis, dan dokumentasi keterbatasan jujur (`dosen_pa_id` di body & SQLite non-row-lock) memberikan fondasi yang sangat kuat dan siap dipertahankan saat Viva.

### Minggu 7 — Modul Jadwal & Ruangan: 3D Conflict Detection & Scheduling Service
- **Observe**: Algoritma deteksi bentrok yang dihasilkan AI mentah rentan terhadap 5 bug klasik (`<=` memblokir kelas *back-to-back*, perbandingan jam sebagai string, lupa cek `hari`, melaporkan `(A,B)` & `(B,A)` dua kali, dan menganggap `time_overlap` sebagai konflik), serta rawan *race condition* jika dua admin menyimpan jadwal bersamaan.
- **Plan**: Membangun 2 versi detektor (`naive` $O(n^2)$ sebagai *ground-truth* + `grouping & sweep-line` $O(n \log n + k)$), mengunci `Ruangan` → `Dosen` dalam urutan tetap anti-deadlock sebelum cek SQL, mengecek kapasitas dengan `max(kuota, enrolled) <= kapasitas`, dan memverifikasi kesamaan keduanya lewat *differential testing* Hypothesis.
- **Act**: Membuat 4 tabel + `krs_detail.kelas_id` & migrasi Alembic (`37bfcb8176c7`), `conflict_detector.py`, `scheduling_service.py`, 4 endpoint `/api/schedules`, benchmark 600 jadwal (2.68 ms vs 19.09 ms), ADR-005, dan `test_scheduling.py`.
- **Reflect**: Pengujian diferensial (`Counter(sweep) == Counter(naive)`) bersama oracle `Counter` slot 1-jam menjamin akurasi algoritma optimal tanpa menambah dependency Interval Tree yang belum diperlukan pada skala 600 jadwal/semester.
