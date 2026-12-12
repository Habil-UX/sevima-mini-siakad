from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from hypothesis import given, settings
from hypothesis import strategies as st
from sqlalchemy.orm import Session

from app.main import app
from app.models.krs import KRS, KRSDetail, KRSStatus
from app.services.gpa_calculator import (
    NilaiRecord,
    Skala,
    determine_predikat,
    hitung_ipk,
    hitung_ips,
)
from app.services.presensi_port import DictPresensiStub

SKALA_MIN_C: dict[str, Skala] = {
    "A": Skala(Decimal("4.00"), True),
    "B": Skala(Decimal("3.00"), True),
    "C": Skala(Decimal("2.00"), True),
    "D": Skala(Decimal("1.00"), False),
    "E": Skala(Decimal("0.00"), False),
}

SKALA_MIN_D: dict[str, Skala] = {
    **SKALA_MIN_C,
    "D": Skala(Decimal("1.00"), True),
}


def _rec(kode: str, sem: str, sks: int, huruf: str) -> NilaiRecord:
    return NilaiRecord(kode_mk=kode, nama_mk=f"MK {kode}", semester=sem, sks=sks, huruf=huruf)


@pytest.mark.parametrize(
    "case_name,records,expected_ipk",
    [
        (
            "semua_A",
            [_rec("MK1", "20241", 3, "A"), _rec("MK2", "20241", 4, "A")],
            Decimal("4.00"),
        ),
        (
            "semester_awal_kosong",
            [],
            Decimal("0.00"),
        ),
        (
            "diulang_E_ke_B_dihitung_sekali",
            [_rec("MK1", "20241", 3, "E"), _rec("MK1", "20242", 3, "B")],
            Decimal("3.00"),
        ),
        (
            "diulang_nilai_baru_lebih_rendah_tetap_ambil_tertinggi",
            [_rec("MK1", "20241", 3, "B"), _rec("MK1", "20242", 3, "C")],
            Decimal("3.00"),
        ),
        (
            "diulang_sks_tidak_dihitung_ganda",
            [
                _rec("MK1", "20241", 4, "C"),
                _rec("MK1", "20242", 4, "A"),
                _rec("MK2", "20242", 4, "C"),
            ],
            Decimal("3.00"),  # (4*4 + 4*2) / 8 = 24 / 8 = 3.00
        ),
        (
            "nilai_E_dikeluarkan_dari_IPK",
            [_rec("MK1", "20241", 3, "A"), _rec("MK2", "20241", 3, "E")],
            Decimal("4.00"),
        ),
        (
            "nilai_D_dikeluarkan_pada_skala_min_C",
            [_rec("MK1", "20241", 3, "A"), _rec("MK2", "20241", 3, "D")],
            Decimal("4.00"),
        ),
        (
            "semua_tidak_lulus_return_0",
            [_rec("MK1", "20241", 3, "D"), _rec("MK2", "20241", 3, "E")],
            Decimal("0.00"),
        ),
        (
            "rounding_half_up_3_125_menjadi_3_13",
            # 25 / 8 = 3.125 -> ROUND_HALF_UP = 3.13 (bukan banker's rounding 3.12)
            [
                _rec("MK1", "20241", 4, "A"),  # 16
                _rec("MK2", "20241", 3, "C"),  # 6
                _rec("MK3", "20241", 1, "B"),  # 3 -> total 25/8 = 3.125
            ],
            Decimal("3.13"),
        ),
        (
            "rounding_2_666_menjadi_2_67",
            [
                _rec("MK1", "20241", 2, "B"),  # 6
                _rec("MK2", "20241", 1, "C"),  # 2 -> 8/3 = 2.6666...
            ],
            Decimal("2.67"),
        ),
        (
            "contoh_rina_video_9_skala_min_C",
            [
                _rec("KAL1", "20241", 3, "E"),
                _rec("ALG", "20241", 4, "A"),
                _rec("ING", "20241", 2, "B"),
                _rec("KAL1", "20242", 3, "B"),
                _rec("SD", "20242", 3, "C"),
                _rec("BD", "20242", 3, "D"),
            ],
            # Lulus: ALG(4*4=16) + ING(2*3=6) + KAL1(3*3=9) + SD(3*2=6) = 37 / 12 = 3.08
            Decimal("3.08"),
        ),
    ],
)
def test_ipk_11_parametrized_cases(
    case_name: str, records: list[NilaiRecord], expected_ipk: Decimal
) -> None:
    assert hitung_ipk(records, SKALA_MIN_C) == expected_ipk, case_name


def test_ips_and_swapped_scale_min_d_and_predikat() -> None:
    rina_records = [
        _rec("KAL1", "20241", 3, "E"),
        _rec("ALG", "20241", 4, "A"),
        _rec("ING", "20241", 2, "B"),
        _rec("KAL1", "20242", 3, "B"),
        _rec("SD", "20242", 3, "C"),
        _rec("BD", "20242", 3, "D"),
    ]
    # IPS termasuk nilai E: Sem 20241 = 22/9 = 2.44; Sem 20242 = 18/9 = 2.00; Sem kosong = 0.00
    assert hitung_ips(rina_records, "20241", SKALA_MIN_C) == Decimal("2.44")
    assert hitung_ips(rina_records, "20242", SKALA_MIN_C) == Decimal("2.00")
    assert hitung_ips(rina_records, "20251", SKALA_MIN_C) == Decimal("0.00")

    # Swap skala sehingga D lulus -> Rina IPK = 40 / 15 = 2.67
    assert hitung_ipk(rina_records, SKALA_MIN_D) == Decimal("2.67")

    # Predikat kelulusan
    assert "Cum Laude" in determine_predikat(Decimal("3.50"))
    assert determine_predikat(Decimal("3.25")) == "Sangat Memuaskan"
    assert determine_predikat(Decimal("2.80")) == "Memuaskan"
    assert determine_predikat(Decimal("2.10")) == "Cukup"
    assert "Belum" in determine_predikat(Decimal("1.90"))


# --- 3 Hypothesis Property-Based Tests (Week 9) ---
COURSE_SKS = {"MK1": 3, "MK2": 4, "MK3": 2, "MK4": 3, "MK5": 4}
record_strategy = st.builds(
    lambda kode, sem, huruf: _rec(kode, sem, COURSE_SKS[kode], huruf),
    kode=st.sampled_from(list(COURSE_SKS.keys())),
    sem=st.sampled_from(["20241", "20242", "20251"]),
    huruf=st.sampled_from(["A", "B", "C", "D", "E"]),
)


@settings(max_examples=200, deadline=None)
@given(records=st.lists(record_strategy, max_size=20))
def test_property_ipk_always_between_0_and_4(records: list[NilaiRecord]) -> None:
    ipk = hitung_ipk(records, SKALA_MIN_C)
    assert Decimal("0.00") <= ipk <= Decimal("4.00")


@settings(max_examples=200, deadline=None)
@given(records=st.lists(record_strategy, max_size=15))
def test_property_adding_grade_A_never_lowers_ipk(records: list[NilaiRecord]) -> None:
    ipk_before = hitung_ipk(records, SKALA_MIN_C)
    ipk_after = hitung_ipk(records + [_rec("NEW_A", "20252", 3, "A")], SKALA_MIN_C)
    assert ipk_after >= ipk_before


@settings(max_examples=200, deadline=None)
@given(records=st.lists(record_strategy, max_size=15), data=st.data())
def test_property_ipk_is_order_independent(
    records: list[NilaiRecord], data: st.DataObject
) -> None:
    shuffled = data.draw(st.permutations(records))
    assert hitung_ipk(records, SKALA_MIN_C) == hitung_ipk(list(shuffled), SKALA_MIN_C)


# --- Integration, Audit Trail, PresensiPort & Multi-Semester PDF Acceptance Tests ---
def test_grade_input_presensi_audit_and_multi_semester_pdf_transcript(
    client: TestClient, db_session: Session
) -> None:
    # 1. Buat mahasiswa Rina & approve PMB
    reg = client.post(
        "/api/pmb/register",
        json={
            "nama_lengkap": "Rina Lestari",
            "email": "rina.lestari@example.com",
            "phone": "081234567890",
            "tanggal_lahir": "2005-07-01",
            "alamat": "Jl. Malioboro No. 1, Yogyakarta",
            "program_studi_id": 1,
            "jalur_masuk_id": 1,
        },
    )
    nim = client.put(f"/api/pmb/approve/{reg.json()['id']}").json()["data"]["nim"]

    # 2. Setup 2 semester KRS untuk Rina (kelas_id 1 -> IF101 dosen 1, kelas_id 2 -> IF103 dosen 2)
    krs1 = KRS(nim=nim, semester="20241", status=KRSStatus.APPROVED, dosen_pa_id=1)
    krs2 = KRS(nim=nim, semester="20242", status=KRSStatus.APPROVED, dosen_pa_id=1)
    db_session.add_all([krs1, krs2])
    db_session.flush()
    db_session.add(KRSDetail(krs_id=krs1.id, kode_mk="IF101", kelas_id=1, nilai="E"))
    db_session.add(KRSDetail(krs_id=krs2.id, kode_mk="IF101", kelas_id=1))
    db_session.add(KRSDetail(krs_id=krs2.id, kode_mk="IF103", kelas_id=2))
    db_session.commit()

    # Konfigurasi stub presensi: kelas 1 -> 74.9% (<75%), kelas 2 -> 75.0% (tepat batas)
    stub = DictPresensiStub(data={(nim, 1): 74.9, (nim, 2): 75.0})
    app.state.presensi_port = stub

    # Tanpa header X-Dosen-Id -> 401
    assert (
        client.put(f"/api/grades/kelas/2/nilai/{nim}", json={"huruf": "A"}).status_code
        == 401
    )

    # Dosen 1 bukan pengampu kelas 2 (pengampunya dosen 2) -> 403 Forbidden
    assert (
        client.put(
            f"/api/grades/kelas/2/nilai/{nim}",
            headers={"X-Dosen-Id": "1"},
            json={"huruf": "A"},
        ).status_code
        == 403
    )

    # Presensi 74.9% di kelas 1 -> 400 AttendanceRequirementError
    low_att = client.put(
        f"/api/grades/kelas/1/nilai/{nim}",
        headers={"X-Dosen-Id": "1"},
        json={"huruf": "B"},
    )
    assert low_att.status_code == 400
    assert "75%" in low_att.json()["detail"]

    # Presensi tepat 75.0% di kelas 2 (dosen 2) -> 200 OK
    ok_init = client.put(
        f"/api/grades/kelas/2/nilai/{nim}",
        headers={"X-Dosen-Id": "2"},
        json={"huruf": "B"},
    )
    assert ok_init.status_code == 200
    assert ok_init.json()["changed"] is True
    assert ok_init.json()["ipk"] == "3.00"

    # Idempotency: PUT huruf yang sama 'B' -> changed=False, tidak tambah audit row
    idem = client.put(
        f"/api/grades/kelas/2/nilai/{nim}",
        headers={"X-Dosen-Id": "2"},
        json={"huruf": "B"},
    )
    assert idem.status_code == 200
    assert idem.json()["changed"] is False

    # Edit nilai tanpa alasan -> 400 AuditReasonRequiredError
    no_reason = client.put(
        f"/api/grades/kelas/2/nilai/{nim}",
        headers={"X-Dosen-Id": "2"},
        json={"huruf": "A"},
    )
    assert no_reason.status_code == 400

    # Edit nilai dengan alasan -> 200 OK & IPK terupdate otomatis menjadi 4.00
    edited = client.put(
        f"/api/grades/kelas/2/nilai/{nim}",
        headers={"X-Dosen-Id": "2"},
        json={"huruf": "A", "reason": "Koreksi rekap nilai UAS"},
    )
    assert edited.status_code == 200
    assert edited.json()["nilai"] == "A"
    assert edited.json()["ipk"] == "4.00"

    # Cek Audit Trail (2 entri: input awal None->B + edit B->A)
    hist_resp = client.get(f"/api/grades/history/{nim}")
    assert hist_resp.status_code == 200
    history = hist_resp.json()
    assert len(history) == 2
    assert history[0]["nilai_lama"] == "B" and history[0]["nilai_baru"] == "A"
    assert history[0]["reason"] == "Koreksi rekap nilai UAS"
    assert history[1]["nilai_lama"] is None and history[1]["nilai_baru"] == "B"

    # Cek IPS & IPK endpoints (string)
    assert client.get(f"/api/grades/ips/{nim}/20242").json()["ips"] == "4.00"
    ipk_body = client.get(f"/api/grades/ipk/{nim}").json()
    assert ipk_body["ipk"] == "4.00"
    assert "Cum Laude" in ipk_body["predikat"]

    # Cek Transcript JSON, HTML, PDF & Form Web Dosen
    tr_json = client.get(f"/api/grades/transcript/{nim}")
    assert tr_json.status_code == 200
    assert tr_json.json()["summary"]["ipk"] == "4.00"
    assert tr_json.json()["summary"]["total_sks_lulus"] == 4

    tr_html = client.get(f"/api/grades/transcript/{nim}/html")
    assert tr_html.status_code == 200
    assert "TRANSKRIP AKADEMIK" in tr_html.text
    assert "Rina Lestari" in tr_html.text

    tr_pdf = client.get(f"/api/grades/transcript/{nim}/pdf")
    assert tr_pdf.status_code == 200
    assert tr_pdf.headers["content-type"] == "application/pdf"
    assert tr_pdf.content.startswith(b"%PDF-")
    assert len(tr_pdf.content) > 1000

    form_resp = client.get("/dosen/input-nilai")
    assert form_resp.status_code == 200
    assert "Form Input" in form_resp.text
