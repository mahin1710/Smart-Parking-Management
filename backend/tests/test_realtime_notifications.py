import uuid
import pytest
from starlette.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.websocket import publish_realtime_event
from app.main import app
from app.models.hardware import Notification


async def login(client, email: str, password: str = "ParkFlow@2026!"):
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()


@pytest.mark.asyncio
async def test_realtime_dashboard_notifications_preferences_and_email_retry(client, test_engine):
    owner = await login(client, "owner@dhakametro.bd")
    admin = await login(client, "admin@dhakametro.bd")
    owner_hdrs = {"Authorization": f"Bearer {owner['access_token']}"}
    org_id = uuid.UUID(owner["active_organization_id"])

    # 1. Dashboard returns all required real-time metrics
    dash = await client.get("/api/v1/analytics/dashboard", headers=owner_hdrs)
    assert dash.status_code == 200, dash.text
    d = dash.json()
    for field in (
        "total_slots",
        "available_slots",
        "reserved_slots",
        "occupied_slots",
        "held_slots",
        "currently_parked_vehicles",
        "todays_reservations",
        "todays_revenue",
        "recent_entries_count",
        "recent_exits_count",
    ):
        assert field in d

    # 2. Notification preferences GET & PATCH
    pref = await client.get("/api/v1/analytics/notifications/preferences", headers=owner_hdrs)
    assert pref.status_code == 200
    assert pref.json()["email_enabled"] is True

    upd = await client.patch(
        "/api/v1/analytics/notifications/preferences",
        headers=owner_hdrs,
        json={"gate_alerts": False},
    )
    assert upd.status_code == 200
    assert upd.json()["gate_alerts"] is False

    # 3. Email retry & read/unread flow
    session_factory = async_sessionmaker(bind=test_engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as db:
        notif = Notification(
            organization_id=org_id,
            user_id=uuid.UUID(owner["user"]["id"]),
            title="Transient Email Test",
            message="Testing retry on failed email",
            category="PAYMENT_CONFIRMATION",
            email_status="PENDING",
            metadata_json={"simulate_email_failure": True},
        )
        db.add(notif)
        await db.commit()
        await db.refresh(notif)
        notif_id = notif.id

    # First retry attempt fails and increments retry_count
    retry1 = await client.post("/api/v1/analytics/notifications/retry-emails", headers=owner_hdrs)
    assert retry1.status_code == 200
    assert retry1.json()["failed"] >= 1

    # Clear simulated failure -> retry succeeds
    async with session_factory() as db:
        n = (await db.execute(select(Notification).where(Notification.id == notif_id))).scalar_one()
        assert n.retry_count == 1
        n.metadata_json = {}
        await db.commit()

    retry2 = await client.post("/api/v1/analytics/notifications/retry-emails", headers=owner_hdrs)
    assert retry2.status_code == 200
    assert retry2.json()["sent"] >= 1

    # Mark notification read & read-all
    mark_one = await client.patch(f"/api/v1/analytics/notifications/{notif_id}/read", headers=owner_hdrs)
    assert mark_one.status_code == 200
    assert mark_one.json()["is_read"] is True

    mark_all = await client.post("/api/v1/analytics/notifications/read-all", headers=owner_hdrs)
    assert mark_all.status_code == 200

    # 4. Multiple simultaneous WebSocket dashboard connections + cross-tenant rejection + PII stripping
    ctg_owner = await login(client, "owner@portcity.bd")
    with TestClient(app) as sync_client:
        # Cross-tenant WS connection must be rejected
        with pytest.raises(Exception):
            with sync_client.websocket_connect(
                f"/api/v1/ws/{ctg_owner['active_organization_id']}?token={owner['access_token']}"
            ):
                pass

        with sync_client.websocket_connect(
            f"/api/v1/ws/{org_id}?token={owner['access_token']}"
        ) as ws1, sync_client.websocket_connect(
            f"/api/v1/ws/{org_id}?token={admin['access_token']}"
        ) as ws2:
            await publish_realtime_event(
                org_id,
                "RESERVATION_HELD",
                {"slot_id": "S-1", "customer_email": "secret@example.com", "qr_payload": "PFQR.SECRET"},
            )
            m1 = ws1.receive_json()
            m2 = ws2.receive_json()
            assert m1["event"] == "RESERVATION_HELD"
            assert m2["event"] == "RESERVATION_HELD"
            assert "customer_email" not in m1["data"]
            assert "qr_payload" not in m2["data"]
