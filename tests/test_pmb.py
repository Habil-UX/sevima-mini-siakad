import re
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.pmb import CalonMahasiswa, StatusPendaftaran
from app.services.nim_generator import generate_nim
from app.services.pmb_service import seed_default_jalur_masuk, seed_default_program_studi


def _sample_payload(**overrides) -> dict:
    data = {
        "nama_lengkap": "Budi Santoso",
        "email": "budi.santoso@example.com",
        "phone": "081234567890",
        "tanggal_lahir": "2005-05-15",
        "alamat": "Jl. Merdeka No. 10, Bandung",
        "program_studi_id": 1,
        "jalur_masuk": "SNBT",
    }
    data.update(overrides)
    return data


def test_register_success(client: TestClient) -> None:
    response = client.post("/api/pmb/register", json=_sample_payload())
    assert response.status_code == 201
    body = response.json()
    assert body["nama_lengkap"] == "Budi Santoso"
    assert body["email"] == "budi.santoso@example.com"
    assert body["status"] == "pending"
    assert body["nim"] is None
    assert body["program_studi"]["kode"] == "001"
    assert body["jalur_masuk"]["nama"] == "SNBT"

    # Uji juga registrasi menggunakan jalur_masuk_id eksplisit (kontrak 3 tabel Video 3)
    by_id_payload = _sample_payload(email="budi.id@example.com", jalur_masuk_id=1)
    by_id_payload.pop("jalur_masuk")
    resp_by_id = client.post("/api/pmb/register", json=by_id_payload)
    assert resp_by_id.status_code == 201
    assert resp_by_id.json()["jalur_masuk"]["nama"] == "SNBP"


def test_register_duplicate_email(client: TestClient) -> None:
    first = client.post("/api/pmb/register", json=_sample_payload())
    assert first.status_code == 201

    duplicate = client.post(
        "/api/pmb/register",
        json=_sample_payload(nama_lengkap="Budi Lain", phone="+6281398765432"),
    )
    assert duplicate.status_code == 409
    assert "sudah terdaftar" in duplicate.json()["detail"].lower()


@pytest.mark.parametrize(
    "bad_phone",
    [
        "1234567890",
        "+14155552671",
        "0211234567",
        "08012345678",
        "08123",
        "not-a-phone",
    ],
)
def test_invalid_phone_format(client: TestClient, bad_phone: str) -> None:
    response = client.post("/api/pmb/register", json=_sample_payload(phone=bad_phone))
    assert response.status_code == 400
    assert response.json()["detail"] == "Validasi input gagal"


@pytest.mark.parametrize(
    "bad_email",
    [
        "bukan-email",
        "user@",
        "@domain.com",
        "user@domain",
    ],
)
def test_invalid_email_format(client: TestClient, bad_email: str) -> None:
    response = client.post("/api/pmb/register", json=_sample_payload(email=bad_email))
    assert response.status_code == 400
    assert response.json()["detail"] == "Validasi input gagal"


def test_register_invalid_prodi_returns_404(client: TestClient) -> None:
    response = client.post(
        "/api/pmb/register",
        json=_sample_payload(email="prodi.missing@example.com", program_studi_id=999),
    )
    assert response.status_code == 404

    bad_jalur = client.post(
        "/api/pmb/register",
        json=_sample_payload(email="jalur.missing@example.com", jalur_masuk_id=999),
    )
    assert bad_jalur.status_code == 404


def test_approve_generate_nim(client: TestClient) -> None:
    year = datetime.now(timezone.utc).year

    r1 = client.post("/api/pmb/register", json=_sample_payload(email="mhs1@example.com"))
    r2 = client.post("/api/pmb/register", json=_sample_payload(email="mhs2@example.com"))
    id1 = r1.json()["id"]
    id2 = r2.json()["id"]

    app1 = client.put(f"/api/pmb/approve/{id1}")
    assert app1.status_code == 200
    data1 = app1.json()["data"]
    assert data1["status"] == "approved"
    assert data1["approved_at"] is not None
    assert data1["nim"] == f"{year}001-0001"
    assert re.match(r"^\d{4}\d{3}-\d{4}$", data1["nim"])

    app2 = client.put(f"/api/pmb/approve/{id2}")
    assert app2.status_code == 200
    data2 = app2.json()["data"]
    assert data2["status"] == "approved"
    assert data2["nim"] == f"{year}001-0002"


def test_approve_idempotent(client: TestClient) -> None:
    reg = client.post("/api/pmb/register", json=_sample_payload(email="idem@example.com"))
    pendaftar_id = reg.json()["id"]

    first_approve = client.put(f"/api/pmb/approve/{pendaftar_id}")
    assert first_approve.status_code == 200
    assert first_approve.json()["idempotent"] is False
    nim_first = first_approve.json()["data"]["nim"]

    second_approve = client.put(f"/api/pmb/approve/{pendaftar_id}")
    assert second_approve.status_code == 200
    assert second_approve.json()["idempotent"] is True
    assert second_approve.json()["data"]["nim"] == nim_first


def test_approve_invalid_data(client: TestClient, db_session: Session) -> None:
    not_found = client.put("/api/pmb/approve/9999")
    assert not_found.status_code == 404

    reg = client.post("/api/pmb/register", json=_sample_payload(email="rejected@example.com"))
    pendaftar_id = reg.json()["id"]

    calon = db_session.get(CalonMahasiswa, pendaftar_id)
    assert calon is not None
    calon.status = StatusPendaftaran.rejected
    db_session.commit()

    rejected_approve = client.put(f"/api/pmb/approve/{pendaftar_id}")
    assert rejected_approve.status_code == 400
    assert "rejected" in rejected_approve.json()["detail"].lower()


def test_get_status_and_stats(client: TestClient, db_session: Session) -> None:
    assert client.get("/api/pmb/status/9999").status_code == 404

    r1 = client.post(
        "/api/pmb/register",
        json=_sample_payload(email="stat1@example.com", jalur_masuk="SNBP", program_studi_id=1),
    )
    r2 = client.post(
        "/api/pmb/register",
        json=_sample_payload(email="stat2@example.com", jalur_masuk="SNBT", program_studi_id=2),
    )
    r3 = client.post(
        "/api/pmb/register",
        json=_sample_payload(email="stat3@example.com", jalur_masuk="Mandiri", program_studi_id=1),
    )

    id1 = r1.json()["id"]
    id3 = r3.json()["id"]

    client.put(f"/api/pmb/approve/{id1}")

    calon3 = db_session.get(CalonMahasiswa, id3)
    assert calon3 is not None
    calon3.status = StatusPendaftaran.rejected
    db_session.commit()

    status_resp = client.get(f"/api/pmb/status/{id1}")
    assert status_resp.status_code == 200
    assert status_resp.json()["status"] == "approved"
    assert status_resp.json()["nim"] is not None

    stats_resp = client.get("/api/pmb/stats")
    assert stats_resp.status_code == 200
    stats = stats_resp.json()
    assert stats["total_pendaftar"] == 3
    assert stats["by_status"]["approved"] == 1
    assert stats["by_status"]["pending"] == 1
    assert stats["by_status"]["rejected"] == 1
    assert stats["by_jalur_masuk"]["SNBP"] == 1
    assert stats["by_jalur_masuk"]["SNBT"] == 1
    assert stats["by_jalur_masuk"]["Mandiri"] == 1
    assert stats["by_program_studi"]["Teknik Informatika"] == 2
    assert stats["by_program_studi"]["Sistem Informasi"] == 1
    assert stats["by_program_studi"]["Teknik Elektro"] == 0


def test_nim_generator_validation_and_swagger_docs(client: TestClient, db_session: Session) -> None:
    with pytest.raises(ValueError):
        generate_nim(tahun=999, kode_prodi="001", db=db_session)

    with pytest.raises(ValueError):
        generate_nim(tahun=2026, kode_prodi="AB", db=db_session)

    assert seed_default_program_studi(db_session) == 0
    assert seed_default_jalur_masuk(db_session) == 0
    assert client.get("/").status_code == 200
    assert client.get("/docs").status_code == 200

