import uuid
from datetime import datetime, timedelta, timezone
import pytest


async def login(client, email: str, password: str = "ParkFlow@2026!"):
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()


@pytest.mark.asyncio
async def test_health(client):
    resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


@pytest.mark.asyncio
async def test_auth_refresh_rotation_and_theft_detection(client):
    data = await login(client, "customer@dhakametro.bd")
    rt1 = data["refresh_token"]

    # Rotate once -> succeeds
    r1 = await client.post("/api/v1/auth/refresh", json={"refresh_token": rt1})
    assert r1.status_code == 200
    rt2 = r1.json()["refresh_token"]
    assert rt2 != rt1

    # Reusing rt1 (theft detection) -> 401 and revokes family
    reuse = await client.post("/api/v1/auth/refresh", json={"refresh_token": rt1})
    assert reuse.status_code == 401

    # rt2 is now also revoked because family was revoked
    r2 = await client.post("/api/v1/auth/refresh", json={"refresh_token": rt2})
    assert r2.status_code == 401


@pytest.mark.asyncio
async def test_tenant_isolation_and_rbac(client):
    dhaka_customer = await login(client, "customer@dhakametro.bd")
    ctg_owner = await login(client, "owner@portcity.bd")

    # Dhaka customer tries to access Port City organization via header -> 403
    resp = await client.get(
        "/api/v1/parking/locations",
        headers={
            "Authorization": f"Bearer {dhaka_customer['access_token']}",
            "X-Organization-Id": ctg_owner["active_organization_id"],
        },
    )
    assert resp.status_code == 403

    # Dhaka customer tries to open gate -> 403
    locs = await client.get(
        "/api/v1/parking/locations",
        headers={"Authorization": f"Bearer {dhaka_customer['access_token']}"},
    )
    assert locs.status_code == 200
    loc_id = locs.json()[0]["id"]

    gate_attempt = await client.post(
        "/api/v1/reservations/gate/manual-open",
        headers={"Authorization": f"Bearer {dhaka_customer['access_token']}"},
        json={"location_id": loc_id, "reason": "Unauthorized test"},
    )
    assert gate_attempt.status_code == 403


@pytest.mark.asyncio
async def test_booking_double_booking_payment_qr_entry_exit_and_replay(client):
    customer = await login(client, "customer@dhakametro.bd")
    gate_op = await login(client, "gate@dhakametro.bd")
    finance = await login(client, "finance@dhakametro.bd")

    cust_hdrs = {"Authorization": f"Bearer {customer['access_token']}"}
    gate_hdrs = {"Authorization": f"Bearer {gate_op['access_token']}"}
    fin_hdrs = {"Authorization": f"Bearer {finance['access_token']}"}

    locs = (await client.get("/api/v1/parking/locations", headers=cust_hdrs)).json()
    loc_id = locs[0]["id"]

    start = datetime.now(timezone.utc) + timedelta(minutes=5)
    end = start + timedelta(hours=2)

    avail = (
        await client.get(
            f"/api/v1/parking/locations/{loc_id}/availability",
            params={"start_time": start.isoformat(), "end_time": end.isoformat()},
            headers=cust_hdrs,
        )
    ).json()
    assert len(avail) > 0
    slot_id = avail[0]["id"]

    # 1. Hold slot
    hold_resp = await client.post(
        "/api/v1/reservations/hold",
        headers=cust_hdrs,
        json={
            "location_id": loc_id,
            "slot_id": slot_id,
            "start_time": start.isoformat(),
            "end_time": end.isoformat(),
        },
    )
    assert hold_resp.status_code == 201, hold_resp.text
    res_id = hold_resp.json()["id"]

    # 2. Attempt overlapping hold on same slot -> 409 Conflict
    dup_resp = await client.post(
        "/api/v1/reservations/hold",
        headers=cust_hdrs,
        json={
            "location_id": loc_id,
            "slot_id": slot_id,
            "start_time": start.isoformat(),
            "end_time": end.isoformat(),
        },
    )
    assert dup_resp.status_code == 409

    # 3. Initiate SSLCommerz payment (idempotent)
    idem_key = f"idem-{uuid.uuid4()}"
    pay_init = await client.post(
        "/api/v1/payments/initiate",
        headers=cust_hdrs,
        json={"reservation_id": res_id, "idempotency_key": idem_key},
    )
    assert pay_init.status_code == 201, pay_init.text
    tran_id = pay_init.json()["transaction_id"]
    payment_id = pay_init.json()["payment_id"]

    # Idempotent retry returns same transaction_id
    pay_retry = await client.post(
        "/api/v1/payments/initiate",
        headers=cust_hdrs,
        json={"reservation_id": res_id, "idempotency_key": idem_key},
    )
    assert pay_retry.status_code == 201
    assert pay_retry.json()["transaction_id"] == tran_id

    # 4. Server-side SSLCommerz verification -> issues QR ticket
    verify_resp = await client.post(
        "/api/v1/payments/sslcommerz/verify",
        json={"transaction_id": tran_id, "val_id": "VAL-TEST-999"},
    )
    assert verify_resp.status_code == 200, verify_resp.text
    qr_payload = verify_resp.json()["qr_payload"]
    assert qr_payload.startswith("PFQR.")

    # 5. Gate Entry Verification
    entry_resp = await client.post(
        "/api/v1/reservations/gate/verify-entry",
        headers=gate_hdrs,
        json={"location_id": loc_id, "qr_payload": qr_payload, "license_plate": "DHK-GA-9999"},
    )
    assert entry_resp.status_code == 200
    assert entry_resp.json()["granted"] is True

    # 6. QR Replay Attack Prevention -> must be denied
    replay_resp = await client.post(
        "/api/v1/reservations/gate/verify-entry",
        headers=gate_hdrs,
        json={"location_id": loc_id, "qr_payload": qr_payload},
    )
    assert replay_resp.status_code == 200
    assert replay_resp.json()["granted"] is False

    # 7. Gate Exit Verification
    exit_resp = await client.post(
        "/api/v1/reservations/gate/verify-exit",
        headers=gate_hdrs,
        json={"location_id": loc_id, "qr_payload": qr_payload},
    )
    assert exit_resp.status_code == 200
    assert exit_resp.json()["granted"] is True

    # 8. Refund request & Finance Manager approval
    ref_req = await client.post(
        "/api/v1/payments/refunds",
        headers=cust_hdrs,
        json={"payment_id": payment_id, "amount": "50.00", "reason": "Early exit partial refund"},
    )
    assert ref_req.status_code == 201
    refund_id = ref_req.json()["id"]

    ref_dec = await client.post(
        f"/api/v1/payments/refunds/{refund_id}/decide",
        headers=fin_hdrs,
        json={"approve": True},
    )
    assert ref_dec.status_code == 200
    assert ref_dec.json()["status"] == "COMPLETED"


@pytest.mark.asyncio
async def test_hardware_device_auth_and_sensor(client):
    hb = await client.post(
        "/api/v1/hardware/heartbeat",
        headers={
            "X-Device-Code": "DEV-GUL-QR-01",
            "X-Device-Token": "dev-secret-gul-qr-01",
        },
        json={"firmware_version": "v2.5.0", "telemetry": {"temp": 38}},
    )
    assert hb.status_code == 200
    assert hb.json()["status"] == "ONLINE"

    bad_hb = await client.post(
        "/api/v1/hardware/heartbeat",
        headers={"X-Device-Code": "DEV-GUL-QR-01", "X-Device-Token": "wrong-token"},
        json={},
    )
    assert bad_hb.status_code == 401
