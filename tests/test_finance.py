import json

from fastapi.testclient import TestClient

from app.services.finance_service import compute_webhook_signature
from app.services.scheduler_jobs import create_finance_scheduler


def _create_student(client: TestClient, email: str) -> str:
    reg = client.post(
        "/api/pmb/register",
        json={
            "nama_lengkap": "Dedi Kurniawan",
            "email": email,
            "phone": "081234567890",
            "tanggal_lahir": "2005-02-14",
            "alamat": "Jl. Pahlawan No. 12, Semarang",
            "program_studi_id": 1,  # Teknik Informatika -> 5.000.000
            "jalur_masuk_id": 1,
        },
    )
    return client.put(f"/api/pmb/approve/{reg.json()['id']}").json()["data"]["nim"]


def test_billing_generation_partial_payment_overdue_and_krs_block(
    client: TestClient,
) -> None:
    nim = _create_student(client, "spp.mhs@example.com")

    # 1. Generate billing awal semester (Teknik = 5.000.000, due_date +14 hari, status unpaid)
    gen = client.post(
        "/api/finance/billings/generate",
        json={"semester": "20252", "semester_start": "2026-02-02"},
    )
    assert gen.status_code == 201
    billings = gen.json()
    assert len(billings) == 1
    b = billings[0]
    assert b["nim"] == nim
    assert b["amount"] == "5000000.00"
    assert b["due_date"] == "2026-02-16"
    assert b["status"] == "unpaid"
    billing_id = b["id"]

    # Idempotent: panggil generate lagi untuk semester sama -> 0 tagihan baru
    assert (
        len(
            client.post(
                "/api/finance/billings/generate",
                json={"semester": "20252", "semester_start": "2026-02-02"},
            ).json()
        )
        == 0
    )

    # 2. Lewat jatuh tempo (as_of 2026-03-02 -> 2 minggu telat = denda Rp 100.000, status overdue)
    late = client.post(f"/api/finance/billings/{billing_id}/late-fee?as_of=2026-03-02")
    assert late.status_code == 200
    assert late.json()["status"] == "overdue"
    assert late.json()["denda"] == "100000.00"

    # 3. Mahasiswa dengan tunggakan overdue DIBLOKIR saat mengisi KRS!
    blocked_krs = client.post(
        "/api/krs/courses",
        json={"nim": nim, "semester": "20252", "kode_mk": "IF101"},
    )
    assert blocked_krs.status_code == 400
    assert "tunggakan" in blocked_krs.json()["detail"].lower()

    # 4. Pembayaran parsial (Rp 2.000.000) -> status 'partial'
    partial = client.post(
        "/api/finance/payments",
        json={"billing_id": billing_id, "amount": "2000000.00", "method_kode": "VA_BCA"},
    )
    assert partial.status_code == 201
    assert partial.json()["billing_status"] == "partial"

    # 5. Lunasi sisa Rp 3.100.000 via Webhook HMAC-SHA256
    webhook_payload = {
        "transaction_id": "GW-TX-001",
        "billing_id": billing_id,
        "amount": "3100000.00",
        "status": "settlement",
        "method_kode": "QRIS",
    }
    raw_body = json.dumps(webhook_payload).encode("utf-8")

    # Signature salah -> 401
    bad_sig = client.post(
        "/api/finance/webhook/payment",
        content=raw_body,
        headers={"Content-Type": "application/json", "X-Webhook-Signature": "invalid"},
    )
    assert bad_sig.status_code == 401

    # Signature valid -> 200 OK, billing jadi 'paid'
    valid_sig = compute_webhook_signature(raw_body)
    ok_hook = client.post(
        "/api/finance/webhook/payment",
        content=raw_body,
        headers={"Content-Type": "application/json", "X-Webhook-Signature": valid_sig},
    )
    assert ok_hook.status_code == 200
    assert ok_hook.json()["billing_status"] == "paid"

    # 6. Setelah lunas, mahasiswa kembali BISA mengisi KRS!
    ok_krs = client.post(
        "/api/krs/courses",
        json={"nim": nim, "semester": "20252", "kode_mk": "IF101"},
    )
    assert ok_krs.status_code == 200

    # 7. Student summary & Dashboard Keuangan + AI Financial Insights
    stu = client.get(f"/api/finance/students/{nim}").json()
    assert stu["sisa"] == "0.00"
    assert stu["has_overdue_arrears"] is False

    dash = client.get("/api/finance/dashboard").json()
    assert dash["summary"]["collection_rate_pct"] == 100.0
    assert len(dash["monthly_payments"]) >= 1
    assert len(dash["ai_recommendations"]) >= 1

    # 8. APScheduler cron job terdaftar
    sched = create_finance_scheduler()
    assert sched.get_job("daily_spp_overdue_reminder") is not None
