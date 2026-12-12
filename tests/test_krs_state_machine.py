import itertools

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.krs import KRS, KRSAuditLog, KRSNotification, KRSStatus
from app.services.krs_exceptions import TransitionError
from app.services.krs_manager import KRSManager

# Daftar 6 transisi valid ditulis manual dari spesifikasi (Minggu 6 + Minggu 8 actor 'system')
VALID_TRANSITIONS = {
    (KRSStatus.DRAFT, KRSStatus.SUBMITTED, "mahasiswa"),
    (KRSStatus.SUBMITTED, KRSStatus.APPROVED, "dosen_pa"),
    (KRSStatus.SUBMITTED, KRSStatus.REVISION, "dosen_pa"),
    (KRSStatus.REVISION, KRSStatus.SUBMITTED, "mahasiswa"),
    (KRSStatus.SUBMITTED, KRSStatus.REVISION, "system"),
    (KRSStatus.APPROVED, KRSStatus.REVISION, "system"),
}

ALL_COMBINATIONS = list(
    itertools.product(list(KRSStatus), list(KRSStatus), ["mahasiswa", "dosen_pa", "system"])
)
ILLEGAL_TRANSITIONS = [c for c in ALL_COMBINATIONS if c not in VALID_TRANSITIONS]


def _create_approved_student(client: TestClient, email: str) -> str:
    reg = client.post(
        "/api/pmb/register",
        json={
            "nama_lengkap": "Andi Pratama",
            "email": email,
            "phone": "081234567890",
            "tanggal_lahir": "2005-04-12",
            "alamat": "Jl. Sudirman No. 20, Jakarta",
            "program_studi_id": 1,
            "jalur_masuk_id": 1,
        },
    )
    assert reg.status_code == 201
    app_resp = client.put(f"/api/pmb/approve/{reg.json()['id']}")
    assert app_resp.status_code == 200
    return app_resp.json()["data"]["nim"]


def test_illegal_transitions_count_is_42() -> None:
    assert len(ALL_COMBINATIONS) == 48
    assert len(ILLEGAL_TRANSITIONS) == 42


@pytest.mark.parametrize("current_state,target_state,actor", ILLEGAL_TRANSITIONS)
def test_all_42_illegal_state_transitions_rejected(
    current_state: KRSStatus, target_state: KRSStatus, actor: str
) -> None:
    krs = KRS(nim="2026001-0001", semester="20252", status=current_state)
    with pytest.raises(TransitionError):
        krs.transition(target_state, actor)
    # Pastikan status tidak termutasi saat gagal
    assert krs.status == current_state


def test_full_krs_workflow_submit_revise_approve_and_audit(
    client: TestClient, db_session: Session
) -> None:
    nim = _create_approved_student(client, "workflow@example.com")

    # 1. Tambah MK IF101 saat DRAFT
    r_add = client.post(
        "/api/krs/courses",
        json={"nim": nim, "semester": "20252", "kode_mk": "IF101"},
    )
    assert r_add.status_code == 200
    v_after_add = r_add.json()["version"]

    # Tidak boleh langsung approve saat masih DRAFT (DRAFT -> APPROVED ilegal = 409)
    skip = client.post(
        f"/api/krs/{nim}/20252/approve",
        json={"dosen_pa_id": 101, "version": v_after_add},
    )
    assert skip.status_code == 409

    # 2. Mahasiswa submit KRS (DRAFT -> SUBMITTED)
    r_sub = client.post(f"/api/krs/{nim}/20252/submit")
    assert r_sub.status_code == 200
    assert r_sub.json()["status"] == "SUBMITTED"
    assert r_sub.json()["submitted_at"] is not None
    v_submitted = r_sub.json()["version"]
    assert v_submitted > v_after_add

    # 3. Dosen PA 101 meminta revisi (SUBMITTED -> REVISION)
    r_rev = client.post(
        f"/api/krs/{nim}/20252/revise",
        json={
            "dosen_pa_id": 101,
            "catatan": "Tambahkan Basis Data",
            "version": v_submitted,
        },
    )
    assert r_rev.status_code == 200
    assert r_rev.json()["status"] == "REVISION"
    assert r_rev.json()["catatan_revisi"] == "Tambahkan Basis Data"

    # 4. Mahasiswa memperbaiki KRS saat REVISION -> version harus ikut naik
    r_add2 = client.post(
        "/api/krs/courses",
        json={"nim": nim, "semester": "20252", "kode_mk": "IF202"},
    )
    assert r_add2.status_code == 200
    assert r_add2.json()["total_sks"] == 6

    # 5. Mahasiswa submit ulang (REVISION -> SUBMITTED)
    r_sub2 = client.post(f"/api/krs/{nim}/20252/submit")
    assert r_sub2.status_code == 200
    v_resubmitted = r_sub2.json()["version"]

    # 6. Dosen PA lain (999) mencoba approve -> 403 Forbidden (Layer 2 Ownership)
    r_forbidden = client.post(
        f"/api/krs/{nim}/20252/approve",
        json={"dosen_pa_id": 999, "version": v_resubmitted},
    )
    assert r_forbidden.status_code == 403

    # 7. Stale version (mengirim versi lama v_submitted) -> 409 Conflict (Optimistic Lock)
    r_stale = client.post(
        f"/api/krs/{nim}/20252/approve",
        json={"dosen_pa_id": 101, "version": v_submitted},
    )
    assert r_stale.status_code == 409
    assert "versi" in r_stale.json()["detail"].lower()

    # 8. Dosen PA 101 approve dengan version terbaru -> 200 APPROVED + audit & notifikasi DB
    r_app = client.post(
        f"/api/krs/{nim}/20252/approve",
        json={"dosen_pa_id": 101, "version": v_resubmitted},
    )
    assert r_app.status_code == 200
    assert r_app.json()["status"] == "APPROVED"
    assert r_app.json()["approved_at"] is not None

    krs_id = r_app.json()["id"]
    audits = db_session.execute(
        select(KRSAuditLog).where(KRSAuditLog.krs_id == krs_id)
    ).scalars().all()
    notifs = db_session.execute(
        select(KRSNotification).where(KRSNotification.krs_id == krs_id)
    ).scalars().all()

    assert len(audits) == 4  # submit, revise, resubmit, approve
    assert len(notifs) == 2  # revise notif + approve notif
    assert any("disetujui" in n.pesan.lower() for n in notifs)


def test_empty_krs_submit_and_blank_revise_rejected(client: TestClient) -> None:
    nim = _create_approved_student(client, "empty@example.com")

    # Buat KRS lalu hapus semua MK sehingga kosong
    client.post("/api/krs/courses", json={"nim": nim, "semester": "20252", "kode_mk": "IF101"})
    client.request(
        "DELETE", "/api/krs/courses", json={"nim": nim, "semester": "20252", "kode_mk": "IF101"}
    )

    r_empty = client.post(f"/api/krs/{nim}/20252/submit")
    assert r_empty.status_code == 400
    assert "kosong" in r_empty.json()["detail"].lower()

    # Tambah lagi & submit, lalu coba revise dengan catatan kosong (whitespace) -> 400
    client.post("/api/krs/courses", json={"nim": nim, "semester": "20252", "kode_mk": "IF101"})
    client.post(f"/api/krs/{nim}/20252/submit")
    r_blank_note = client.post(
        f"/api/krs/{nim}/20252/revise",
        json={"dosen_pa_id": 101, "catatan": "   "},
    )
    assert r_blank_note.status_code == 400


def test_approve_transaction_rollback_on_failure(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    nim = _create_approved_student(client, "rollback@example.com")
    client.post("/api/krs/courses", json={"nim": nim, "semester": "20252", "kode_mk": "IF101"})
    client.post(f"/api/krs/{nim}/20252/submit")

    def _boom_commit() -> None:
        raise RuntimeError("Simulasi kegagalan DB saat commit")

    monkeypatch.setattr(db_session, "commit", _boom_commit)
    manager = KRSManager(db_session)
    with pytest.raises(RuntimeError):
        manager.approve_krs(nim=nim, semester="20252", dosen_pa_id=101)

    # Setelah rollback, status KRS tetap SUBMITTED dan tidak ada notifikasi yatim
    krs_after = db_session.execute(
        select(KRS).where(KRS.nim == nim, KRS.semester == "20252")
    ).scalar_one()
    assert krs_after.status == KRSStatus.SUBMITTED
    notifs = db_session.execute(
        select(KRSNotification).where(KRSNotification.krs_id == krs_after.id)
    ).scalars().all()
    assert len(notifs) == 0


def test_bonus_csp_krs_recommender(client: TestClient) -> None:
    # IF201 (Hari 3, 09:00-11:00, 4 SKS - wajib) bentrok dengan IF204 (Hari 3, 10:00-12:00, 3 SKS - pilihan)
    # IF203 (Hari 3, 11:00-13:30, 3 SKS - pilihan) back-to-back dengan IF201 -> harus ikut terpilih!
    resp = client.post(
        "/api/krs/recommend",
        json={
            "max_sks": 24,
            "courses": [
                {"kode_mk": "IF201", "is_wajib": True},
                {"kode_mk": "IF204", "is_wajib": False},
                {"kode_mk": "IF203", "is_wajib": False},
                {"kode_mk": "IF101", "is_wajib": True},
            ],
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    selected_codes = {mk["kode_mk"] for mk in body["recommended_courses"]}
    assert "IF201" in selected_codes
    assert "IF101" in selected_codes
    assert "IF203" in selected_codes
    assert "IF204" not in selected_codes
    assert "IF204" in body["skipped_kode_mk"]
    assert body["mandatory_count"] == 2
    assert body["total_sks"] == 10
