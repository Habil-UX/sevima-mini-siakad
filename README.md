# Sistem Informasi Akademik (SEVIMA-Mini) — Desain Arsitektur UML (Minggu 1 & Minggu 2)

Repositori ini berisi seluruh artefak perancangan arsitektur sistem informasi akademik (**SEVIMA-Mini**) untuk **Minggu 1 (Eksplorasi Domain, Class Diagram UML, Audit SOLID, ADR)** dan **Minggu 2 (Refinement, Use Case Diagram, Sequence Diagram PMB & KRS, Sinkronisasi Cross-Diagram, dan Laporan Final UML)**.

## Ringkasan Arsitektur

Arsitektur **SEVIMA-Mini** dirancang menggunakan pendekatan **OOAD**, prinsip **SOLID**, serta **Strategy Pattern**, **Factory Pattern**, dan **Service/Controller Layering** agar modular, mudah diuji, dan siap masuk ke fase implementasi (Minggu 3–16):
1. **Hierarki Aktor & Pengguna (LSP-Compliant)**: Memisahkan `User` (autentikasi dasar) dari `AcademicUser` (`Mahasiswa`, `Dosen`) serta `Admin` dan `CalonMahasiswa`.
2. **Entitas Domain Akademik Inti**: `Course`, `CoursePrerequisite`, `Schedule`, `Enrollment`, `Grade`, dan `Payment` dengan relasi *Composition*, *Aggregation*, dan *Associative Class* yang bebas *circular dependency*.
3. **Layanan Aplikasi & Mesin Validasi (SRP, OCP, DIP)**: `SistemPMB`, `PaymentService`, `NotificationService`, `KRSController`, `KRSManager`, `KRSValidator` + `ValidationRule` (Strategy Pattern), dan `UserFactory` (Factory Pattern). Seluruh class ramping (≤ 4 method).

## Struktur Repositori

```text
.
├── diagrams/
│   ├── class-diagram-v1.mmd       # Class Diagram UML awal (Minggu 1 v1)
│   ├── class-diagram.mmd          # Class Diagram UML final (v2.1 — SOLID & sinkron Minggu 2)
│   ├── usecase-diagram-v1.mmd     # Use Case Diagram draft awal (Minggu 2 v1)
│   ├── usecase-diagram.mmd        # Use Case Diagram final (<<include>> & <<extend>>)
│   ├── sequence-pmb.mmd           # Sequence Diagram PMB (+ alternate flow error handling)
│   └── sequence-krs.mmd           # Sequence Diagram Validasi KRS (+ Strategy & Dosen PA)
├── prompts/
│   ├── ai-usage-log.md            # AI Usage Log & refleksi OPAR (AI-First Charter)
│   ├── minggu-1-prompts.md        # Kumpulan prompt engineering Minggu 1
│   └── minggu-2-prompts.md        # Kumpulan prompt engineering Minggu 2
├── docs/
│   ├── ai-usage-log.md            # Perbandingan detail hasil AI vs revisi manual
│   ├── ADR-architecture-decisions.md  # Source Markdown ADR
│   ├── ADR-architecture-decisions.pdf # Architecture Decision Record (1 halaman PDF)
│   ├── Final-UML-diagram.md       # Source Markdown Laporan Final UML
│   └── Final-UML-diagram.pdf      # Laporan Final UML Diagram (PDF)
└── README.md                      # Ringkasan arsitektur, analisis domain & indeks artefak
```

## Analisis Domain (5 Modul Utama)

1. **Modul PMB (Penerimaan Mahasiswa Baru)**: Mengelola pendaftaran `CalonMahasiswa`, validasi berkas oleh `SistemPMB`, tagihan pendaftaran via `PaymentService`, penanganan kegagalan/pembatalan, serta konversi menjadi `Mahasiswa` baru melalui `UserFactory.konversiKeMahasiswa()`.
2. **Modul KRS (Kartu Rencana Studi)**: Mengelola pengajuan mata kuliah melalui `KRSController` → `KRSManager` → `KRSValidator` (Strategy Pattern: `MaxSKSValidationRule` ≤ 24 SKS, `PrerequisiteValidationRule`, `DuplicateEnrollmentRule`, `ScheduleConflictRule`), menyimpan `Enrollment` (`Draft` → `Pending Approval` → `Approved`/`Rejected`), dan notifikasi persetujuan `Dosen` PA.
3. **Modul Jadwal (Schedule)**: Mengelola jadwal perkuliahan (`Course *-- Schedule`), penugasan dosen pengampu (`Dosen o-- Schedule`), dan deteksi bentrok jadwal (`Schedule.cekJadwalBentrok()`).
4. **Modul Nilai (Grade)**: Mengelola pencatatan nilai (`Enrollment *-- Grade`), konversi huruf & bobot, serta perhitungan IPK dan transkrip.
5. **Modul Pembayaran (Payment)**: Mengelola tagihan PMB dan UKT secara polimorfik (`User -- Payment`) melalui `PaymentService` dan verifikasi `Admin`.

## Tautan Artefak

### Diagram UML (Mermaid)
- [Class Diagram Awal (v1)](diagrams/class-diagram-v1.mmd)
- [Class Diagram Final (v2.1 — SOLID & Synced)](diagrams/class-diagram.mmd)
- [Use Case Diagram Draft (v1)](diagrams/usecase-diagram-v1.mmd)
- [Use Case Diagram Final](diagrams/usecase-diagram.mmd)
- [Sequence Diagram — Pendaftaran PMB](diagrams/sequence-pmb.mmd)
- [Sequence Diagram — Validasi KRS & Prasyarat](diagrams/sequence-krs.mmd)

### Dokumentasi & Laporan
- [Prompt Engineering Minggu 1](prompts/minggu-1-prompts.md)
- [Prompt Engineering Minggu 2](prompts/minggu-2-prompts.md)
- [Prompt Engineering Minggu 3](prompts/minggu-3-prompts.md)
- [AI Usage Log & OPAR Charter](prompts/ai-usage-log.md)
- [AI Usage Log & Analisis Revisi](docs/ai-usage-log.md)
- [Architecture Decision Record (ADR)](docs/ADR-architecture-decisions.md)
- [Laporan Final UML Diagram](docs/Final-UML-diagram.md)

---

## Panduan Menjalankan Modul PMB (Minggu 3 — FastAPI)

### 1. Instalasi Dependencies
```bash
pip install -r requirements.txt
```

### 2. Migrasi Database (Alembic)
```bash
# Terapkan migrasi terbaru
alembic upgrade head

# Uji rollback migrasi (opsional)
alembic downgrade -1
alembic upgrade head
```

### 3. Menjalankan Server FastAPI & Swagger UI
```bash
uvicorn app.main:app --reload
```
- **API Base URL**: `http://127.0.0.1:8000`
- **Swagger UI (Dokumentasi Interaktif)**: `http://127.0.0.1:8000/docs`
- Saat startup pertama kali, aplikasi otomatis melakukan *seeding* 3 program studi default (`001` Teknik Informatika, `002` Sistem Informasi, `003` Teknik Elektro).

### 4. Daftar Endpoint REST API (`/api/pmb`)
| Method | Endpoint | Deskripsi | Status Code |
| :---: | :--- | :--- | :--- |
| `POST` | `/api/pmb/register` | Registrasi calon mahasiswa baru (status awal `pending`) | `201`, `400`, `404`, `409` |
| `GET` | `/api/pmb/status/{id}` | Cek detail pendaftaran, status, dan NIM | `200`, `404` |
| `PUT` | `/api/pmb/approve/{id}` | Approve pendaftar & generate NIM via `nim_counter` (idempotent) | `200`, `400`, `404`, `409` |
| `PUT` | `/api/pmb/reject/{id}` | Tolak pendaftar `pending` (terminal state `rejected`) | `200`, `404`, `409` |
| `GET` | `/api/pmb/stats` | Ringkasan statistik SQL (`GROUP BY` + `OUTER JOIN`) | `200` |

### 5. Daftar Endpoint Modul KRS (`/api/krs` — Minggu 5 & 6)
| Method | Endpoint | Deskripsi | Status Code |
| :---: | :--- | :--- | :--- |
| `POST` | `/api/krs/courses` | Tambah mata kuliah ke KRS (`DRAFT`/`REVISION`) dengan Chain of Responsibility | `200`, `400`, `404`, `409` |
| `DELETE` | `/api/krs/courses` | Hapus mata kuliah dari KRS (`DRAFT`/`REVISION`) | `200`, `404`, `409` |
| `GET` | `/api/krs/{nim}/{semester}` | Lihat detail KRS, `version`, & total SKS mahasiswa per semester | `200`, `404` |
| `GET` | `/api/krs/{nim}/{semester}/validate` | Validasi menyeluruh (*collect-all*) seluruh MK dalam KRS | `200`, `404` |
| `POST` | `/api/krs/{nim}/{semester}/submit` | Submit KRS oleh Mahasiswa (`DRAFT`/`REVISION` → `SUBMITTED`) | `200`, `400`, `404`, `409` |
| `POST` | `/api/krs/{nim}/{semester}/approve` | Approve KRS oleh Dosen PA (`SUBMITTED` → `APPROVED`, ACID + optimistic lock) | `200`, `403`, `404`, `409` |
| `POST` | `/api/krs/{nim}/{semester}/revise` | Minta revisi KRS oleh Dosen PA (`SUBMITTED` → `REVISION`, catatan wajib) | `200`, `400`, `403`, `404`, `409` |
| `POST` | `/api/krs/recommend` | **Bonus (+10%)**: Rekomendasi jadwal KRS optimal berbasis CSP Backtracking | `200`, `404` |

### 6. Daftar Endpoint Modul Jadwal & Ruangan (`/api/schedules` — Minggu 7 & 8)
| Method | Endpoint | Deskripsi | Status Code |
| :---: | :--- | :--- | :--- |
| `POST` | `/api/schedules` | Buat jadwal kuliah baru (lock `Ruangan`→`Dosen`, cek bentrok 3D & kapasitas) | `201`, `400`, `404`, `409` |
| `PUT` | `/api/schedules/{id}` | Perbarui jadwal (invalidate KRS, catat Outbox, commit, lalu notify Observers) | `200`, `400`, `404`, `409` |
| `DELETE` | `/api/schedules/{id}` | Hapus jadwal (invalidate KRS, catat Outbox, commit, lalu notify Observers) | `200`, `404` |
| `GET` | `/api/schedules/conflicts` | Daftar seluruh `room_conflict` & `lecturer_conflict` (Sweep-Line $O(n \log n + k)$) | `200` |
| `GET` | `/api/schedules/conflicts/{id}/suggestions` | Saran alternatif jadwal tervalidasi AI 4-tahap (`X-Role: admin_akademik`) | `200`, `403`, `404` |
| `POST` | `/api/schedules/conflicts/{id}/apply` | Terapkan saran AI via *"Satu Pintu"* (`SchedulingService.update_jadwal`) | `200`, `403`, `404`, `409` |
| `GET` | `/api/schedules/export.ics` | Ekspor jadwal ke format iCalendar `.ics` (CRLF, `UID`, `SEQUENCE`, `RRULE`) | `200` |
| `GET` | `/admin/conflict-resolver` | Halaman Admin Conflict Resolver Dashboard (UI) | `200` |

- **Sequence Diagram Observer Pattern**: [docs/sequence-observer.mmd](docs/sequence-observer.mmd)

### 7. Daftar Endpoint Modul Nilai & Transkrip (`/api/grades` — Minggu 9 & 10)
| Method | Endpoint | Deskripsi | Status Code |
| :---: | :--- | :--- | :--- |
| `PUT` | `/api/grades/kelas/{kelas_id}/nilai/{nim}` | Input/edit nilai oleh dosen pengampu (`X-Dosen-Id`, cek presensi ≥ 75%, audit trail) | `200`, `400`, `401`, `403`, `404` |
| `GET` | `/api/grades/ips/{nim}/{semester}` | Hitung IPS semester (string `Decimal` `ROUND_HALF_UP`) | `200`, `404` |
| `GET` | `/api/grades/ipk/{nim}` | Hitung IPK kumulatif & predikat kelulusan (*compute-on-read*) | `200`, `404` |
| `GET` | `/api/grades/history/{nim}` | Riwayat perubahan nilai (*append-only audit trail*) | `200` |
| `GET` | `/api/grades/transcript/{nim}` | Full academic record (JSON) | `200`, `404` |
| `GET` | `/api/grades/transcript/{nim}/html` | Pratinjau HTML Transkrip Akademik resmi (Jinja2) | `200`, `404` |
| `GET` | `/api/grades/transcript/{nim}/pdf` | Download Transkrip Akademik resmi PDF (ReportLab) | `200`, `404` |
| `GET` | `/dosen/input-nilai` | Form web sederhana input & edit nilai dosen | `200` |

### 8. Daftar Endpoint Modul Keuangan SPP (`/api/finance` — Minggu 11)
| Method | Endpoint | Deskripsi | Status Code |
| :---: | :--- | :--- | :--- |
| `POST` | `/api/finance/billings/generate` | Generate tagihan SPP awal semester untuk mahasiswa aktif | `201` |
| `POST` | `/api/finance/billings/{id}/late-fee` | Hitung denda keterlambatan & tandai `overdue` | `200`, `404` |
| `POST` | `/api/finance/payments` | Catat pembayaran manual (`partial`/`paid`) | `201`, `404` |
| `POST` | `/api/finance/webhook/payment` | Webhook payment gateway (verifikasi HMAC-SHA256) | `200`, `401` |
| `GET` | `/api/finance/students/{nim}` | Ringkasan tagihan per mahasiswa (total, bayar, sisa) | `200` |
| `GET` | `/api/finance/dashboard` | Dashboard keuangan, collection rate per prodi & AI report | `200` |

### 9. Daftar Endpoint Modul Presensi QR (`/api/attendance` — Minggu 12)
| Method | Endpoint | Deskripsi | Status Code |
| :---: | :--- | :--- | :--- |
| `GET` | `/api/attendance/qr/{schedule_id}` | Generate PNG QR Code + JWT HS256 (`X-Attendance-Token`) | `200`, `404` |
| `POST` | `/api/attendance/scan` | Scan QR presensi (rate limit `429`, enrollment `403`, hadir/terlambat) | `200`, `400`, `403`, `429` |
| `GET` | `/api/attendance/report/student/{nim}` | Persentase kehadiran mahasiswa per MK | `200` |
| `GET` | `/api/attendance/report/kelas/{id}/warnings` | Daftar mahasiswa presensi `< 75%` (warning) | `200`, `404` |
| `GET` | `/api/attendance/report/kelas/{id}/export.xlsx` | Ekspor laporan presensi kelas ke Excel `.xlsx` | `200`, `404` |
| `GET` | `/api/attendance/insights` | AI Attendance Analyzer (pola absen & *early warning*) | `200` |

### 10. Menjalankan Unit Tests & Coverage (Minimum 80%)
```bash
pytest tests/ -v --cov=app --cov-report=term-missing --cov-fail-under=80
```
