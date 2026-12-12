from datetime import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.krs import KRS, KRSDetail, KRSStatus, Matakuliah
from app.services.krs_manager import KRSManager, seed_default_krs_data
from app.services.krs_validators import build_chain


def _create_approved_student(client: TestClient, email: str = "krs.mhs@example.com") -> str:
    reg = client.post(
        "/api/pmb/register",
        json={
            "nama_lengkap": "Sinta Wijaya",
            "email": email,
            "phone": "081234567890",
            "tanggal_lahir": "2005-03-10",
            "alamat": "Jl. Diponegoro No. 5, Surabaya",
            "program_studi_id": 1,
            "jalur_masuk_id": 1,
        },
    )
    assert reg.status_code == 201
    pendaftar_id = reg.json()["id"]
    app_resp = client.put(f"/api/pmb/approve/{pendaftar_id}")
    assert app_resp.status_code == 200
    return app_resp.json()["data"]["nim"]


def test_prasyarat_relationship_direction(db_session: Session) -> None:
    kalkulus2 = db_session.get(Matakuliah, "IF102")
    kalkulus1 = db_session.get(Matakuliah, "IF101")
    assert kalkulus2 is not None and kalkulus1 is not None
    assert [mk.kode_mk for mk in kalkulus2.prasyarat] == ["IF101"]
    assert kalkulus1.prasyarat == []


def test_add_and_remove_course_api(client: TestClient) -> None:
    nim = _create_approved_student(client)

    add_resp = client.post(
        "/api/krs/courses",
        json={"nim": nim, "semester": "20252", "kode_mk": "IF101"},
    )
    assert add_resp.status_code == 200
    body = add_resp.json()
    assert body["status"] == "DRAFT"
    assert body["total_sks"] == 3
    assert [d["kode_mk"] for d in body["details"]] == ["IF101"]

    get_resp = client.get(f"/api/krs/{nim}/20252")
    assert get_resp.status_code == 200
    assert get_resp.json()["total_sks"] == 3

    del_resp = client.request(
        "DELETE",
        "/api/krs/courses",
        json={"nim": nim, "semester": "20252", "kode_mk": "IF101"},
    )
    assert del_resp.status_code == 200
    assert del_resp.json()["total_sks"] == 0
    assert del_resp.json()["details"] == []


def test_duplicate_enrollment_rejected(client: TestClient) -> None:
    nim = _create_approved_student(client, "dup@example.com")
    r1 = client.post(
        "/api/krs/courses", json={"nim": nim, "semester": "20252", "kode_mk": "IF101"}
    )
    assert r1.status_code == 200

    r2 = client.post(
        "/api/krs/courses", json={"nim": nim, "semester": "20252", "kode_mk": "IF101"}
    )
    assert r2.status_code == 400
    assert "double enrollment" in r2.json()["detail"].lower()


def test_sks_exact_24_allowed_and_25_rejected(
    client: TestClient, db_session: Session
) -> None:
    nim = _create_approved_student(client, "sks24@example.com")

    # Buat 6 MK @ 4 SKS (total 24 SKS) pada hari berbeda + 1 MK 1 SKS (total 25)
    for i in range(1, 7):
        db_session.add(
            Matakuliah(
                kode_mk=f"SK{i:02d}",
                nama=f"Mata Kuliah SKS {i}",
                sks=4,
                hari=i,
                jam_mulai=time(16, 0),
                jam_selesai=time(18, 0),
            )
        )
    db_session.add(
        Matakuliah(
            kode_mk="SK07",
            nama="Mata Kuliah Ke-25",
            sks=1,
            hari=6,
            jam_mulai=time(18, 0),
            jam_selesai=time(19, 0),
        )
    )
    db_session.commit()

    for i in range(1, 7):
        resp = client.post(
            "/api/krs/courses",
            json={"nim": nim, "semester": "20252", "kode_mk": f"SK{i:02d}"},
        )
        assert resp.status_code == 200

    # Tepat 24 SKS harus diperbolehkan
    assert client.get(f"/api/krs/{nim}/20252").json()["total_sks"] == 24

    # Tambah 1 SKS lagi (total 25) harus ditolak dengan angka eksplisit
    over = client.post(
        "/api/krs/courses",
        json={"nim": nim, "semester": "20252", "kode_mk": "SK07"},
    )
    assert over.status_code == 400
    assert "25" in over.json()["detail"]
    assert "24" in over.json()["detail"]


def test_prerequisite_unmet_and_met_with_numeric_grade(
    client: TestClient, db_session: Session
) -> None:
    nim = _create_approved_student(client, "prereq@example.com")

    # 1. Belum pernah ambil IF101 (Kalkulus I) -> gagal ambil IF102 (Kalkulus II)
    fail_no_history = client.post(
        "/api/krs/courses",
        json={"nim": nim, "semester": "20252", "kode_mk": "IF102"},
    )
    assert fail_no_history.status_code == 400
    assert "Prasyarat tidak terpenuhi: Kalkulus I" in fail_no_history.json()["detail"]

    # 2. Ambil IF101 di semester sebelumnya (20251) tapi nilai D (bobot 1.0 < 2.0) -> tetap gagal
    prev_krs = KRS(nim=nim, semester="20251", status=KRSStatus.APPROVED)
    db_session.add(prev_krs)
    db_session.flush()
    prev_detail = KRSDetail(krs_id=prev_krs.id, kode_mk="IF101", nilai="D")
    db_session.add(prev_detail)
    db_session.commit()

    fail_grade_d = client.post(
        "/api/krs/courses",
        json={"nim": nim, "semester": "20252", "kode_mk": "IF102"},
    )
    assert fail_grade_d.status_code == 400
    assert "Kalkulus I" in fail_grade_d.json()["detail"]

    # 3. Ubah nilai menjadi B (bobot 3.0 >= 2.0) -> membuktikan bukan string compare ('B' < 'C')
    prev_detail.nilai = "B"
    db_session.commit()

    ok_grade_b = client.post(
        "/api/krs/courses",
        json={"nim": nim, "semester": "20252", "kode_mk": "IF102"},
    )
    assert ok_grade_b.status_code == 200
    assert [d["kode_mk"] for d in ok_grade_b.json()["details"]] == ["IF102"]


def test_schedule_conflict_overlap_and_back_to_back_allowed(
    client: TestClient, db_session: Session
) -> None:
    nim = _create_approved_student(client, "sched@example.com")

    # Luluskan prasyarat IF103 (Dasar Pemrograman) di semester 20251 dengan nilai C (2.0)
    prev_krs = KRS(nim=nim, semester="20251", status=KRSStatus.APPROVED)
    db_session.add(prev_krs)
    db_session.flush()
    db_session.add(KRSDetail(krs_id=prev_krs.id, kode_mk="IF103", nilai="C"))
    db_session.commit()

    # Tambah IF201 (Hari 3, 09:00 - 11:00)
    r_if201 = client.post(
        "/api/krs/courses",
        json={"nim": nim, "semester": "20252", "kode_mk": "IF201"},
    )
    assert r_if201.status_code == 200

    # Tambah IF203 (Hari 3, 11:00 - 13:30) -> back-to-back TIDAK bentrok!
    r_back_to_back = client.post(
        "/api/krs/courses",
        json={"nim": nim, "semester": "20252", "kode_mk": "IF203"},
    )
    assert r_back_to_back.status_code == 200

    # Tambah IF204 (Hari 3, 10:00 - 12:00) -> partial overlap dengan IF201 & IF203 -> BENTROK!
    r_overlap = client.post(
        "/api/krs/courses",
        json={"nim": nim, "semester": "20252", "kode_mk": "IF204"},
    )
    assert r_overlap.status_code == 400
    assert "jadwal bentrok" in r_overlap.json()["detail"].lower()


def test_status_guard_and_validate_krs_collect_all(
    client: TestClient, db_session: Session
) -> None:
    nim = _create_approved_student(client, "guard@example.com")

    # Error 404 untuk NIM / MK tidak ada
    assert (
        client.post(
            "/api/krs/courses",
            json={"nim": "9999999-9999", "semester": "20252", "kode_mk": "IF101"},
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/krs/courses",
            json={"nim": nim, "semester": "20252", "kode_mk": "UNKNOWN"},
        ).status_code
        == 404
    )

    # Tambah IF101 saat DRAFT
    assert (
        client.post(
            "/api/krs/courses",
            json={"nim": nim, "semester": "20252", "kode_mk": "IF101"},
        ).status_code
        == 200
    )

    # Validate KRS valid
    val_ok = client.get(f"/api/krs/{nim}/20252/validate")
    assert val_ok.status_code == 200
    assert val_ok.json()["valid"] is True
    assert val_ok.json()["errors"] == []

    # Ubah status ke SUBMITTED -> add & remove harus ditolak 409 Conflict
    krs_row = db_session.query(KRS).filter_by(nim=nim, semester="20252").one()
    krs_row.status = KRSStatus.SUBMITTED
    db_session.commit()

    assert (
        client.post(
            "/api/krs/courses",
            json={"nim": nim, "semester": "20252", "kode_mk": "IF202"},
        ).status_code
        == 409
    )
    assert (
        client.request(
            "DELETE",
            "/api/krs/courses",
            json={"nim": nim, "semester": "20252", "kode_mk": "IF101"},
        ).status_code
        == 409
    )

    # Ubah ke REVISION -> kembali boleh edit
    krs_row.status = KRSStatus.REVISION
    db_session.commit()
    assert (
        client.post(
            "/api/krs/courses",
            json={"nim": nim, "semester": "20252", "kode_mk": "IF202"},
        ).status_code
        == 200
    )

    # Uji collect-all saat ada data korup (misal MK tanpa prasyarat masuk langsung ke DB)
    db_session.add(KRSDetail(krs_id=krs_row.id, kode_mk="IF102"))
    db_session.commit()
    val_fail = client.get(f"/api/krs/{nim}/20252/validate")
    assert val_fail.status_code == 200
    assert val_fail.json()["valid"] is False
    assert any("Kalkulus I" in err for err in val_fail.json()["errors"])

    # Uji helper build_chain & idempotent seeder
    with pytest.raises(ValueError):
        build_chain([])
    assert seed_default_krs_data(db_session) == {"skala_nilai": 0, "matakuliah": 0}
    assert isinstance(KRSManager(db_session), KRSManager)
