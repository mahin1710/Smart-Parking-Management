import asyncio
import uuid
from datetime import datetime, timedelta, timezone
import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.enums import QRTicketStatus, ReservationStatus
from app.models.hardware import Notification
from app.models.payment import Refund
from app.models.reservation import QRTicket, Reservation
from app.services.reservation_service import expire_stale_holds


async def login(client, email: str, password: str = "ParkFlow@2026!"):
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()


@pytest.mark.asyncio
async def test_simultaneous_booking_attempts_and_idempotency(client):
    cust1 = await login(client, "customer@dhakametro.bd")
    admin = await login(client, "admin@dhakametro.bd")
    # Register a second customer in the same org
    reg2 = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "racer2@dhakametro.bd",
            "password": "Password@123",
            "full_name": "Second Customer",
            "organization_slug": "dhaka-metro",
        },
    )
    assert reg2.status_code == 201
    cust2 = reg2.json()

    h1 = {"Authorization": f"Bearer {cust1['access_token']}"}
    h2 = {"Authorization": f"Bearer {cust2['access_token']}"}
    ha = {"Authorization": f"Bearer {admin['access_token']}"}

    locs = (await client.get("/api/v1/parking/locations", headers=h1)).json()
    loc_id = locs[0]["id"]
    floors = (await client.get(f"/api/v1/parking/locations/{loc_id}/floors", headers=h1)).json()
    zones = (await client.get(f"/api/v1/parking/locations/{loc_id}/zones", headers=h1)).json()

    start = datetime.now(timezone.utc) + timedelta(hours=3)
    end = start + timedelta(hours=2)

    avail = (
        await client.get(
            f"/api/v1/parking/locations/{loc_id}/availability",
            headers=h1,
            params={
                "start_time": start.isoformat(),
                "end_time": end.isoformat(),
                "floor_id": floors[0]["id"],
                "zone_id": zones[0]["id"],
            },
        )
    ).json()
    assert len(avail) >= 1
    slot_id = avail[0]["id"]

    # Simultaneous hold attempts from two different customers for the same slot & overlapping window
    payload1 = {
        "location_id": loc_id,
        "slot_id": slot_id,
        "start_time": start.isoformat(),
        "end_time": end.isoformat(),
        "idempotency_key": f"idem-c1-{uuid.uuid4()}",
    }
    payload2 = {
        "location_id": loc_id,
        "slot_id": slot_id,
        "start_time": (start + timedelta(minutes=30)).isoformat(),
        "end_time": (end + timedelta(minutes=30)).isoformat(),
        "idempotency_key": f"idem-c2-{uuid.uuid4()}",
    }

    r1, r2 = await asyncio.gather(
        client.post("/api/v1/reservations/hold", headers=h1, json=payload1),
        client.post("/api/v1/reservations/hold", headers=h2, json=payload2),
    )
    statuses = sorted([r1.status_code, r2.status_code])
    assert statuses == [201, 409], f"Expected [201, 409], got {statuses}: {r1.text} | {r2.text}"

    winner_resp = r1 if r1.status_code == 201 else r2
    winner_hdrs = h1 if r1.status_code == 201 else h2
    winner_payload = payload1 if r1.status_code == 201 else payload2
    winner_id = winner_resp.json()["id"]

    # Idempotent retry by the winning customer returns the exact same reservation
    retry = await client.post("/api/v1/reservations/hold", headers=winner_hdrs, json=winner_payload)
    assert retry.status_code == 201
    assert retry.json()["id"] == winner_id

    # Duplicate payment initiation with same idempotency key returns same transaction
    pay_key = f"pay-idem-{uuid.uuid4()}"
    p1 = await client.post(
        "/api/v1/payments/initiate",
        headers=winner_hdrs,
        json={"reservation_id": winner_id, "idempotency_key": pay_key, "gateway": "SSLCOMMERZ"},
    )
    p2 = await client.post(
        "/api/v1/payments/initiate",
        headers=winner_hdrs,
        json={"reservation_id": winner_id, "idempotency_key": pay_key, "gateway": "SSLCOMMERZ"},
    )
    assert p1.status_code == 201 and p2.status_code == 201
    assert p1.json()["transaction_id"] == p2.json()["transaction_id"]

    # Complete payment -> RESERVED + QR issued
    verify = await client.post(
        "/api/v1/payments/sslcommerz/verify",
        headers=winner_hdrs,
        json={"transaction_id": p1.json()["transaction_id"], "val_id": f"VAL-{uuid.uuid4().hex[:8]}"},
    )
    assert verify.status_code == 200
    assert verify.json()["qr_payload"]

    # Customer cancels reservation -> policy refund created, QR revoked, notification recorded
    cancel = await client.post(f"/api/v1/reservations/{winner_id}/cancel", headers=winner_hdrs)
    assert cancel.status_code == 200
    assert cancel.json()["status"] == ReservationStatus.CANCELLED.value

    # Admin can still inspect locations after test
    assert (await client.get("/api/v1/parking/locations", headers=ha)).status_code == 200


@pytest.mark.asyncio
async def test_expired_hold_and_payment_timeout_release_slot(client, test_engine):
    cust = await login(client, "customer@dhakametro.bd")
    hdrs = {"Authorization": f"Bearer {cust['access_token']}"}

    locs = (await client.get("/api/v1/parking/locations", headers=hdrs)).json()
    loc_id = locs[0]["id"]
    start = datetime.now(timezone.utc) + timedelta(hours=8)
    end = start + timedelta(hours=2)

    avail = (
        await client.get(
            f"/api/v1/parking/locations/{loc_id}/availability",
            headers=hdrs,
            params={"start_time": start.isoformat(), "end_time": end.isoformat()},
        )
    ).json()
    slot_id = avail[0]["id"]

    hold = await client.post(
        "/api/v1/reservations/hold",
        headers=hdrs,
        json={
            "location_id": loc_id,
            "slot_id": slot_id,
            "start_time": start.isoformat(),
            "end_time": end.isoformat(),
        },
    )
    assert hold.status_code == 201
    res_id = uuid.UUID(hold.json()["id"])

    # Simulate hold/payment timeout in DB
    session_factory = async_sessionmaker(bind=test_engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as db:
        await db.execute(
            update(Reservation)
            .where(Reservation.id == res_id)
            .values(
                status=ReservationStatus.PAYMENT_PENDING.value,
                hold_expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
            )
        )
        await db.commit()
        expired_count = await expire_stale_holds(db)
        assert expired_count >= 1

    # Slot is now available again for the exact same window
    rehold = await client.post(
        "/api/v1/reservations/hold",
        headers=hdrs,
        json={
            "location_id": loc_id,
            "slot_id": slot_id,
            "start_time": start.isoformat(),
            "end_time": end.isoformat(),
        },
    )
    assert rehold.status_code == 201
