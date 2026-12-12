# Kumpulan Prompt Engineering — Minggu 6 (State Machine KRS, Transaksi ACID & Hypothesis Testing)

---

## Prompt 1 — State Machine Transition Table & Optimistic Locking
```text
Tambahkan State Machine pada model KRS di app/models/krs.py:
- KRS_TRANSITION_TABLE memetakan (KRSStatus, actor) -> set[KRSStatus]:
  (DRAFT, mahasiswa) -> {SUBMITTED}
  (SUBMITTED, dosen_pa) -> {APPROVED, REVISION}
  (REVISION, mahasiswa) -> {SUBMITTED}
- Pisahkan method check_transition(target_state, actor) dan transition(target_state, actor)
  agar submit_krs bisa fail-fast sebelum validasi penuh, dan hanya transition() yang boleh mengubah status.
- Tambahkan kolom version (SQLAlchemy version_id_col), submitted_at, approved_at, updated_at, catatan_revisi,
  serta tabel krs_audit_log dan krs_notification + migrasi Alembic dengan rollback.
```

---

## Prompt 2 — ACID Transactions (`submit_krs`, `approve_krs`, `revise_krs`) & Polymorphic Exceptions
```text
Implementasikan hierarki exception polimorfik (KRSError 400, ForbiddenError 403, KRSNotFoundError 404,
TransitionError 409, KRSLockedError 409) dengan satu FastAPI exception handler di app/main.py.
Pada KRSManager:
- Sentuh krs.updated_at saat add_course/remove_course agar version_id_col ikut naik.
- submit_krs: lock KRS -> check_transition dulu -> tolak KRS kosong -> re-validate seluruh MK -> transition -> commit.
- approve_krs & revise_krs: lock KRS -> cek expected_version (409) -> cek ownership dosen_pa_id (403) ->
  transition -> catat timestamp/catatan (wajib pada revise) -> insert KRSAuditLog + KRSNotification -> single commit / rollback.
Tambahkan 3 endpoint POST (/submit, /approve, /revise) dan bonus CSP Backtracking Recommender (/recommend).
```

---

## Prompt 3 — Exhaustive 28 Illegal Transitions & Hypothesis Property-Based Tests (1000 Examples)
```text
Buat tests/test_krs_state_machine.py dan tests/test_krs_properties.py:
1. Gunakan itertools.product(4 states, 4 states, 2 actors) = 32 kombinasi, kurangi 4 transisi valid manual,
   lalu uji seluruh 28 transisi ilegal harus melempar TransitionError tanpa mengubah krs.status.
2. Property-based test Hypothesis (@settings(max_examples=1000)) in-memory untuk SKSValidator:
   assert total <= 24 (safety) DAN setiap penolakan hanya terjadi bila current_total + sks > 24 (soundness).
3. Property-based test Hypothesis untuk ConflictValidator memakai independent slot-set oracle
   (bukan memanggil ulang ConflictValidator._is_overlapping).
4. Uji stale version (409), wrong dosen_pa_id (403), transaksi rollback saat commit gagal, dan bonus CSP recommender.
```
