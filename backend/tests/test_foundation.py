import pytest
from sqlalchemy import inspect, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.base import Base
from app.models import (
    HardwareDevice,
    Organization,
    ParkingFloor,
    ParkingLocation,
    ParkingSlot,
    ParkingZone,
    SubscriptionPlan,
    User,
)


EXPECTED_TABLES = {
    "subscription_plans",
    "organizations",
    "users",
    "organization_memberships",
    "refresh_tokens",
    "parking_locations",
    "parking_floors",
    "parking_zones",
    "parking_slots",
    "pricing_policies",
    "vehicles",
    "reservations",
    "qr_tickets",
    "gate_access_logs",
    "payments",
    "refunds",
    "hardware_devices",
    "notifications",
    "audit_logs",
}


@pytest.mark.asyncio
async def test_liveness_and_readiness_health_endpoints(client):
    live_resp = await client.get("/health")
    assert live_resp.status_code == 200
    live_data = live_resp.json()
    assert live_data["status"] == "ok"
    assert live_data["app"] == "PARKFLOW"

    ready_resp = await client.get("/health/ready")
    assert ready_resp.status_code == 200
    ready_data = ready_resp.json()
    assert ready_data["status"] == "ok"
    assert ready_data["database"] == "ok"
    assert ready_data["redis"] in {"ok", "unavailable"}


@pytest.mark.asyncio
async def test_database_tables_and_seed_initialized(test_engine):
    assert EXPECTED_TABLES.issubset(set(Base.metadata.tables.keys()))

    async with test_engine.connect() as conn:
        table_names = await conn.run_sync(lambda sync_conn: set(inspect(sync_conn).get_table_names()))
    assert EXPECTED_TABLES.issubset(table_names)

    session_factory = async_sessionmaker(bind=test_engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as db_session:
        orgs = (await db_session.execute(select(Organization))).scalars().all()
        plans = (await db_session.execute(select(SubscriptionPlan))).scalars().all()
        users = (await db_session.execute(select(User))).scalars().all()
        locations = (await db_session.execute(select(ParkingLocation))).scalars().all()
        floors = (await db_session.execute(select(ParkingFloor))).scalars().all()
        zones = (await db_session.execute(select(ParkingZone))).scalars().all()
        slots = (await db_session.execute(select(ParkingSlot))).scalars().all()
        devices = (await db_session.execute(select(HardwareDevice))).scalars().all()

    assert len(orgs) >= 2
    assert len(plans) >= 2
    assert len(users) >= 8
    assert len(locations) >= 2
    assert len(floors) >= 2
    assert len(zones) >= 2
    assert len(slots) >= 10
    assert len(devices) >= 2
