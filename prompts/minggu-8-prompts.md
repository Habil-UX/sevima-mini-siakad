# Kumpulan Prompt Engineering — Minggu 8 (Observer Pattern, Outbox, AI Rescheduling & Integrasi KRS)

---

## Prompt 1 — Observer Pattern, Transactional Outbox & Anti-Bug Guardrails
```text
Implementasikan Observer Pattern dan Transactional Outbox di app/observers/schedule_observer.py dan app/models/outbox.py:
- EventType (SCHEDULE_CHANGED, SCHEDULE_DELETED) dan frozen dataclass ScheduleEvent (event_id, event_type, before, after).
- ScheduleSubject: attach() menolak duplikasi observer, detach(), notify() iterasi atas salinan list dengan try/except
  per observer agar 1 observer error tidak menghentikan observer lain.
- 3 Observers: StudentObserver, LecturerObserver (notifikasi dosen baru DAN dosen lama jika diganti), AdminObserver.
- LogChannel mensimulasikan EMAIL/SMS/PUSH dengan deduplikasi idempotency key (event_id, recipient, channel).
- OutboxDispatcher.run() memproses baris pending (FOR UPDATE SKIP LOCKED, maks 5 attempts -> failed) SETELAH commit().
- Wire observers SEKALI saat FastAPI startup (lifespan), bukan di dalam request handler.
```

---

## Prompt 2 — Integrasi Invalidasi KRS (`system` Actor) & Mermaid Sequence Diagram
```text
Tambahkan aktor 'system' ke KRS_TRANSITION_TABLE untuk transisi SUBMITTED -> REVISION dan APPROVED -> REVISION.
Buat app/services/krs_invalidator.py yang memanggil krs.transition(KRSStatus.REVISION, 'system') tanpa memanggil commit(),
lalu panggil di dalam transaksi SchedulingService.update_jadwal() dan delete_jadwal().
Perbarui uji state machine menjadi 48 kombinasi (6 valid, 42 ilegal) dan buat Mermaid Sequence Diagram aktual
di docs/sequence-observer.mmd yang memastikan commit() muncul SEBELUM notify().
```

---

## Prompt 3 — AI Rescheduling 4-Stage Filter, Conflict Resolver UI & Export `.ics`
```text
Buat app/services/ai_rescheduler.py dengan LLMClient Protocol, compute_available_slots() deterministik,
dan 4-Stage Validation Filter (1. safe JSON [...] parse, 2. Pydantic schema, 3. DB room & capacity check,
4. detect_schedule_conflict candidate id=-1) mengembalikan maksimal 3 saran.
Tambahkan endpoint Admin (header X-Role: admin_akademik) GET /conflicts/{id}/suggestions dan
POST /conflicts/{id}/apply (prinsip Satu Pintu -> SchedulingService.update_jadwal()),
halaman HTML /admin/conflict-resolver, serta GET /api/schedules/export.ics (CRLF, UID stabil, SEQUENCE, RRULE UNTIL UTC).
```
