import uuid
from datetime import datetime, timedelta, timezone
import pytest


async def login(client, email: str, password: str = "ParkFlow@2026!"):
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()


@pytest.mark.asyncio
async def test_itemized_pricing_callbacks_receipts_reconciliation_and_finance(client):
    cust = await login(client, "customer@dhakametro.bd")
    finance = await login(client, "finance@dhakametro.bd")
    admin = await login(client, "admin@dhakametro.bd")
    cust_hdrs = {"Authorization": f"Bearer {cust['access_token']}"}
    fin_hdrs = {"Authorization": f"Bearer {finance['access_token']}"}
    admin_hdrs = {"Authorization": f"Bearer {admin['access_token']}"}

    # Configure org tax, service fee, and EV charging fee
    await client.patch(
        "/api/v1/organizations/current",
        headers=admin_hdrs,
        json={
            "settings_json": {
                "ev_charging_fee_per_hour": "40.00",
                "service_fee_pct": "5.00",
                "tax_rate_pct": "10.00",
            }
        },
    )

    locs = (await client.get("/api/v1/parking/locations", headers=cust_hdrs)).json()
    loc_id = locs[0]["id"]
    start = datetime.now(timezone.utc) + timedelta(hours=20)
    end = start + timedelta(hours=2)

    avail = (
        await client.get(
            f"/api/v1/parking/locations/{loc_id}/availability",
            headers=cust_hdrs,
            params={"start_time": start.isoformat(), "end_time": end.isoformat()},
        )
    ).json()
    assert len(avail) >= 2

    # 1. Itemized quote check
    quote = await client.post(
        "/api/v1/parking/quote",
        headers=cust_hdrs,
        json={
            "location_id": loc_id,
            "slot_id": avail[0]["id"],
            "start_time": start.isoformat(),
            "end_time": end.isoformat(),
        },
    )
    assert quote.status_code == 200, quote.text
    qdata = quote.json()
    assert float(qdata["service_fee"]) > 0
    assert float(qdata["tax_amount"]) > 0
    assert len(qdata["line_items"]) >= 3

    # 2. Hold slot 0 & test failure callback
    hold1 = await client.post(
        "/api/v1/reservations/hold",
        headers=cust_hdrs,
        json={
            "location_id": loc_id,
            "slot_id": avail[0]["id"],
            "start_time": start.isoformat(),
            "end_time": end.isoformat(),
            "idempotency_key": f"hold-fail-{uuid.uuid4()}",
        },
    )
    assert hold1.status_code == 201
    res1_id = hold1.json()["id"]

    init1 = await client.post(
        "/api/v1/payments/initiate",
        headers=cust_hdrs,
        json={"reservation_id": res1_id, "idempotency_key": f"pay-fail-{uuid.uuid4()}", "gateway": "SSLCOMMERZ"},
    )
    assert init1.status_code == 201
    tran1 = init1.json()["transaction_id"]

    # Success callback without val_id must fail (never trust client redirect)
    bad_cb = await client.post(
        "/api/v1/payments/sslcommerz/callback",
        json={"transaction_id": tran1, "status": "success"},
    )
    assert bad_cb.status_code == 400

    # Fail callback marks payment FAILED and releases reservation
    fail_cb = await client.post(
        "/api/v1/payments/sslcommerz/callback",
        json={"transaction_id": tran1, "status": "fail"},
    )
    assert fail_cb.status_code == 200
    assert fail_cb.json()["payment"]["status"] == "FAILED"

    # 3. Hold slot 1, test idempotent initiate, server-side verify, duplicate payment prevention, receipt & refund
    hold2 = await client.post(
        "/api/v1/reservations/hold",
        headers=cust_hdrs,
        json={
            "location_id": loc_id,
            "slot_id": avail[1]["id"],
            "start_time": start.isoformat(),
            "end_time": end.isoformat(),
            "idempotency_key": f"hold-ok-{uuid.uuid4()}",
        },
    )
    assert hold2.status_code == 201
    res2_id = hold2.json()["id"]

    pay_idem = f"pay-ok-{uuid.uuid4()}"
    init2a = await client.post(
        "/api/v1/payments/initiate",
        headers=cust_hdrs,
        json={"reservation_id": res2_id, "idempotency_key": pay_idem, "gateway": "SSLCOMMERZ"},
    )
    init2b = await client.post(
        "/api/v1/payments/initiate",
        headers=cust_hdrs,
        json={"reservation_id": res2_id, "idempotency_key": pay_idem, "gateway": "SSLCOMMERZ"},
    )
    assert init2a.json()["payment_id"] == init2b.json()["payment_id"]

    pay_id = init2a.json()["payment_id"]
    tran2 = init2a.json()["transaction_id"]

    verify = await client.post(
        "/api/v1/payments/sslcommerz/verify",
        headers=cust_hdrs,
        json={"transaction_id": tran2, "val_id": f"VAL-{uuid.uuid4()}"},
    )
    assert verify.status_code == 200
    assert verify.json()["payment"]["status"] == "SUCCEEDED"

    # Duplicate payment on already paid reservation blocked
    dup_pay = await client.post(
        "/api/v1/payments/initiate",
        headers=cust_hdrs,
        json={"reservation_id": res2_id, "idempotency_key": f"pay-dup-{uuid.uuid4()}", "gateway": "SSLCOMMERZ"},
    )
    assert dup_pay.status_code == 409

    # Receipt generation
    rcp = await client.get(f"/api/v1/payments/{pay_id}/receipt", headers=cust_hdrs)
    assert rcp.status_code == 200
    assert rcp.json()["receipt_number"] == f"RCP-{tran2}"

    # Refund request + duplicate refund prevention
    amt = init2a.json()["amount"]
    ref1 = await client.post(
        "/api/v1/payments/refunds",
        headers=cust_hdrs,
        json={"payment_id": pay_id, "amount": amt, "reason": "Test full refund"},
    )
    assert ref1.status_code == 201
    ref_dup = await client.post(
        "/api/v1/payments/refunds",
        headers=cust_hdrs,
        json={"payment_id": pay_id, "amount": "10.00", "reason": "Duplicate refund attempt"},
    )
    assert ref_dup.status_code == 409

    # Finance Manager approves refund
    dec = await client.post(
        f"/api/v1/payments/refunds/{ref1.json()['id']}/decide",
        headers=fin_hdrs,
        json={"approve": True},
    )
    assert dec.status_code == 200
    assert dec.json()["status"] == "COMPLETED"
    assert dec.json()["gateway_refund_ref"]

    # Reconciliation & Finance Dashboard
    rec = await client.post("/api/v1/payments/reconcile", headers=fin_hdrs)
    assert rec.status_code == 200

    fdash = await client.get("/api/v1/payments/finance-dashboard", headers=fin_hdrs)
    assert fdash.status_code == 200
    assert fdash.json()["currency"] == "BDT"
    assert fdash.json()["total_transactions"] >= 2
