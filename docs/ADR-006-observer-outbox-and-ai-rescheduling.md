# Architecture Decision Record (ADR-006): Observer Pattern, Transactional Outbox, AI Rescheduling 4-Stage Filter & iCalendar (Minggu 8)

**Status**: Accepted | **Tanggal**: Minggu 8 | **Lingkup**: Observer/Outbox Notifikasi, Integrasi Invalidasi KRS (`system` actor), AI Rescheduling, Conflict Resolver UI & Export `.ics`

---

## 1. Konteks
Saat jadwal kuliah diubah atau dihapus oleh Admin Akademik, sistem harus: (a) mengembalikan KRS `SUBMITTED`/`APPROVED` yang terdampak ke `REVISION`, (b) memberi notifikasi ke Mahasiswa, Dosen (termasuk dosen lama bila diganti), dan Admin via 3 kanal (`EMAIL`/`SMS`/`PUSH`), serta (c) menyediakan saran penjadwalan ulang berbantuan AI tanpa risiko halusinasi slot.

## 2. Keputusan Arsitektur

### A. Transactional Outbox & `commit()` Sebelum `notify()`
- **Masalah**: Memanggil kanal eksternal langsung di dalam `SchedulingService.update_jadwal()` sebelum `commit()` melanggar OCP, membuat error email me-rollback perubahan jadwal yang valid, dan berisiko mengirim notifikasi palsu bila DB gagal commit.
- **Keputusan**: `SchedulingService` memperbarui `jadwal` (`sequence += 1`), memanggil `invalidate_affected_krs()` (tanpa `commit`), dan menyisipkan baris `OutboxEvent` (`status='pending'`) dalam **satu transaksi tunggal**. `OutboxDispatcher.run()` baru dijalankan **setelah `commit()` berhasil** dengan `FOR UPDATE SKIP LOCKED` (maks 5 retry → `failed`) serta *idempotency key* per `(event_id, recipient, channel)` pada `LogChannel`.

### B. Observer Pattern (`Protocol`) & Fault Isolation
- Menggunakan `typing.Protocol` (`ScheduleObserver`, `NotificationChannel`) dan frozen `ScheduleEvent` (immutable).
- `ScheduleSubject` melakukan deduplikasi di `attach()`, mengiterasi salinan daftar observer, serta membungkus tiap `observer.update(event)` dalam `try/except` terpisah agar satu observer rusak tidak membungkam observer lain.
- Seluruh observer di-wire **sekali saat startup aplikasi** (`lifespan`), bukan di dalam request handler FastAPI.

### C. Integrasi KRS via Aktor `system` (State Machine Discipline)
- Menambahkan aktor `"system"` pada `KRS_TRANSITION_TABLE` (`SUBMITTED → REVISION` dan `APPROVED → REVISION`) sehingga invalidasi KRS tetap melalui `krs.transition()` (tidak memutasi `status` langsung), menghasilkan 48 kombinasi total (6 valid, 42 ilegal teruji *exhaustive*).

### D. AI-Powered Rescheduling ("AI Suggests, Our Validator Decides") & Prinsip "Satu Pintu"
- Kode deterministik `compute_available_slots()` menghitung slot kosong lebih dulu; AI hanya memilih dari slot tersebut.
- Seluruh output `LLMClient` disaring **4-Stage Validation Filter**: (1) safe JSON `[...]` parsing, (2) Pydantic schema, (3) DB room & capacity check, (4) `detect_schedule_conflict()` dengan candidate `id = -1`.
- Tombol **"Terapkan"** di `/admin/conflict-resolver` memanggil `POST /api/schedules/conflicts/{id}/apply` (dilindungi `X-Role: admin_akademik`) yang meneruskan langsung ke `SchedulingService.update_jadwal()` (**Satu Pintu**) agar cek bentrok, invalidasi KRS, Outbox, dan notifikasi tetap berjalan atomik.

### E. Ekspor Kalender `.ics` (RFC 5545)
- `export_schedules_to_ics()` menghasilkan `VCALENDAR` berakhiran **CRLF (`\r\n`)**, `UID` stabil (`jadwal-{id}@sevima-mini.local`), `SEQUENCE` dari `jadwal.sequence`, dan `DTSTART`/`DTEND`/`RRULE UNTIL` dalam UTC (`Z`).
