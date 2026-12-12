import asyncio
import uuid
from datetime import datetime, timedelta, timezone
import pytest
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.reservation import QRTicket, Reservation


async def login(client, email: str, password: str = "ParkFlow@2026!"):
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _create_confirmed_booking(client, cust_hdrs, loc_id: str, slot_id: str, start: datetime, end: datetime):
    hold = await client.post(
        "/api/v1/reservations/hold",
        headers=cust_hdrs,
        json={
            "location_id": loc_id,
            "slot_id": slot_id,
            "start_time": start.isoformat(),
            "end_time": end.isoformat(),
            "idempotency_key": f"qrtest-{uuid.uuid4()}",
        },
    )
    assert hold.status_code == 201, hold.text
    res_id = hold.json()["id"]

    init_pay = await client.post(
        "/api/v1/payments/initiate",
        headers=cust_hdrs,
        json={"reservation_id": res_id, "idempotency_key": f"pay-{uuid.uuid4()}", "gateway": "SSLCOMMERZ"},
    )
    assert init_pay.status_code == 201, init_pay.text

    verify = await client.post(
        "/api/v1/payments/sslcommerz/verify",
        headers=cust_hdrs,
        json={"transaction_id": init_pay.json()["transaction_id"], "val_id": f"VAL-{uuid.uuid4()}"},
    )
    assert verify.status_code == 200, verify.text
    return res_id, verify.json()["qr_payload"]


@pytest.mark.asyncio
async def test_qr_invalid_tampered_expired_simultaneous_and_overstay_exit(client, test_engine):
    cust = await login(client, "customer@dhakametro.bd")
    gate = await login(client, "gate@dhakametro.bd")
    cust_hdrs = {"Authorization": f"Bearer {cust['access_token']}"}
    gate_hdrs = {"Authorization": f"Bearer {gate['access_token']}"}

    locs = (await client.get("/api/v1/parking/locations", headers=cust_hdrs)).json()
    loc_id = locs[0]["id"]
    start = datetime.now(timezone.utc) + timedelta(minutes=5)
    end = start + timedelta(hours=2)

    avail = (
        await client.get(
            f"/api/v1/parking/locations/{loc_id}/availability",
            headers=cust_hdrs,
            params={"start_time": start.isoformat(), "end_time": end.isoformat()},
        )
    ).json()
    assert len(avail) >= 2

    # 1. Invalid QR scan
    bad_scan = await client.post(
        "/api/v1/reservations/gate/verify-entry",
        headers=gate_hdrs,
        json={"location_id": loc_id, "qr_payload": "PFQR.NONEXISTENT.0000000000000000"},
    )
    assert bad_scan.status_code == 200
    assert bad_scan.json()["granted"] is False
    assert bad_scan.json()["action"] == "ENTRY_DENIED"

    # 2. Book slot 0 -> test tampered HMAC signature
    res1_id, qr1 = await _create_confirmed_booking(client, cust_hdrs, loc_id, avail[0]["id"], start, end)
    parts = qr1.split(".")
    tampered_qr = f"{parts[0]}.{parts[1]}.0000000000000000"
    tampered_scan = await client.post(
        "/api/v1/reservations/gate/verify-entry",
        headers=gate_hdrs,
        json={"location_id": loc_id, "qr_payload": tampered_qr},
    )
    assert tampered_scan.status_code == 200
    assert tampered_scan.json()["granted"] is False
    assert "signature" in tampered_scan.json()["message"].lower()

    # 3. Simultaneous entry scan requests on qr1 -> exactly 1 succeeds, 1 denied
    sim_a, sim_b = await asyncio.gather(
        client.post(
            "/api/v1/reservations/gate/verify-entry",
            headers=gate_hdrs,
            json={"location_id": loc_id, "qr_payload": qr1},
        ),
        client.post(
            "/api/v1/reservations/gate/verify-entry",
            headers=gate_hdrs,
            json={"location_id": loc_id, "qr_payload": qr1},
        ),
    )
    results = [sim_a.json(), sim_b.json()]
    assert sum(1 for r in results if r["granted"] is True) == 1
    assert sum(1 for r in results if r["granted"] is False) == 1

    # Duplicate scan after entry -> denied
    dup_scan = await client.post(
        "/api/v1/reservations/gate/verify-entry",
        headers=gate_hdrs,
        json={"location_id": loc_id, "qr_payload": qr1},
    )
    assert dup_scan.json()["granted"] is False

    # 4. Overstay exit flow: move res1 end_time 3 hours into the past
    session_factory = async_sessionmaker(bind=test_engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as db:
        await db.execute(
            update(Reservation)
            .where(Reservation.id == uuid.UUID(res1_id))
            .values(end_time=datetime.now(timezone.utc) - timedelta(hours=3))
        )
        await db.commit()

    # First exit check without overstay settlement -> PAYMENT_REQUIRED
    exit_req = await client.post(
        "/api/v1/reservations/gate/verify-exit",
        headers=gate_hdrs,
        json={"location_id": loc_id, "qr_payload": qr1, "confirm_overstay_payment": False},
    )
    assert exit_req.status_code == 200
    assert exit_req.json()["granted"] is False
    assert exit_req.json()["payment_required"] is True
    assert float(exit_req.json()["overstay_amount"]) > 0

    # Confirm overstay payment & authorize exit
    exit_ok = await client.post(
        "/api/v1/reservations/gate/verify-exit",
        headers=gate_hdrs,
        json={"location_id": loc_id, "qr_payload": qr1, "confirm_overstay_payment": True},
    )
    assert exit_ok.status_code == 200
    assert exit_ok.json()["granted"] is True
    assert exit_ok.json()["overstay_settled"] is True

    # 5. Expired ticket test on slot 1
    res2_id, qr2 = await _create_confirmed_booking(client, cust_hdrs, loc_id, avail[1]["id"], start, end)
    async with session_factory() as db:
        await db.execute(
            update(QRTicket)
            .where(QRTicket.reservation_id == uuid.UUID(res2_id))
            .values(valid_until=datetime.now(timezone.utc) - timedelta(minutes=10))
        )
        await db.commit()

    exp_scan = await client.post(
        "/api/v1/reservations/gate/verify-entry",
        headers=gate_hdrs,
        json={"location_id": loc_id, "qr_payload": qr2},
    )
    assert exp_scan.status_code == 200
    assert exp_scan.json()["granted"] is False
    assert "expired" in exp_scan.json()["message"].lower()

    # 6. Gate dashboard returns entries, exits, invalid scans, parked & active lists
    dash = await client.get(
        "/api/v1/reservations/gate/dashboard",
        headers=gate_hdrs,
        params={"location_id": loc_id},
    )
    assert dash.status_code == 200
    ddata = dash.json()
    assert len(ddata["recent_entries"]) >= 1
    assert len(ddata["recent_exits"]) >= 1
    assert len(ddata["invalid_scans"]) >= 1
