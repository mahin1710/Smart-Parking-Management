import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Query
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, enforce_location_scope, require_permissions, require_tenant_id
from app.core.exceptions import ConflictException, NotFoundException
from app.db.session import get_db
from app.models.enums import ReservationStatus, UserRole
from app.models.parking import (
    ParkingFloor,
    ParkingLocation,
    ParkingSlot,
    ParkingZone,
    PricingPolicy,
)
from app.models.reservation import Reservation, Vehicle
from app.schemas.parking import (
    FloorCreate,
    FloorOut,
    LocationCreate,
    LocationOut,
    PriceQuoteRequest,
    PriceQuoteResponse,
    PricingPolicyCreate,
    PricingPolicyOut,
    SlotCreate,
    SlotOut,
    SlotUpdate,
    VehicleCreate,
    VehicleOut,
    ZoneCreate,
    ZoneOut,
)
from app.services.pricing_service import calculate_booking_quote

router = APIRouter(prefix="/parking", tags=["Parking Topology & Pricing"])

ACTIVE_BOOKING_STATUSES = [
    ReservationStatus.HELD.value,
    ReservationStatus.PAYMENT_PENDING.value,
    ReservationStatus.RESERVED.value,
    ReservationStatus.OCCUPIED.value,
]


@router.get("/locations", response_model=list[LocationOut])
async def list_locations(
    ctx: AuthContext = Depends(require_permissions("locations:read")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    stmt = select(ParkingLocation).where(ParkingLocation.organization_id == org_id)
    if ctx.assigned_location_ids:
        stmt = stmt.where(ParkingLocation.id.in_([uuid.UUID(x) for x in ctx.assigned_location_ids]))
    rows = (await db.execute(stmt)).scalars().all()
    return list(rows)


@router.post("/locations", response_model=LocationOut, status_code=201)
async def create_location(
    payload: LocationCreate,
    ctx: AuthContext = Depends(require_permissions("locations:write")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    existing = (
        await db.execute(
            select(ParkingLocation).where(
                ParkingLocation.organization_id == org_id,
                ParkingLocation.code == payload.code,
            )
        )
    ).scalar_one_or_none()
    if existing:
        raise ConflictException("Location code already exists in this organization")
    loc = ParkingLocation(organization_id=org_id, **payload.model_dump())
    db.add(loc)
    await db.commit()
    await db.refresh(loc)
    return loc


@router.get("/locations/{location_id}/floors", response_model=list[FloorOut])
async def list_floors(
    location_id: uuid.UUID,
    ctx: AuthContext = Depends(require_permissions("locations:read")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    enforce_location_scope(ctx, location_id)
    rows = (
        await db.execute(
            select(ParkingFloor)
            .where(ParkingFloor.organization_id == org_id, ParkingFloor.location_id == location_id)
            .order_by(ParkingFloor.sort_order.asc())
        )
    ).scalars().all()
    return list(rows)


@router.post("/floors", response_model=FloorOut, status_code=201)
async def create_floor(
    payload: FloorCreate,
    ctx: AuthContext = Depends(require_permissions("locations:write")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    enforce_location_scope(ctx, payload.location_id)
    floor = ParkingFloor(organization_id=org_id, **payload.model_dump())
    db.add(floor)
    await db.commit()
    await db.refresh(floor)
    return floor


@router.get("/locations/{location_id}/zones", response_model=list[ZoneOut])
async def list_zones(
    location_id: uuid.UUID,
    ctx: AuthContext = Depends(require_permissions("locations:read")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    enforce_location_scope(ctx, location_id)
    rows = (
        await db.execute(
            select(ParkingZone).where(ParkingZone.organization_id == org_id, ParkingZone.location_id == location_id)
        )
    ).scalars().all()
    return list(rows)


@router.post("/zones", response_model=ZoneOut, status_code=201)
async def create_zone(
    payload: ZoneCreate,
    ctx: AuthContext = Depends(require_permissions("locations:write")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    enforce_location_scope(ctx, payload.location_id)
    zone = ParkingZone(organization_id=org_id, **payload.model_dump())
    db.add(zone)
    await db.commit()
    await db.refresh(zone)
    return zone


@router.get("/locations/{location_id}/slots", response_model=list[SlotOut])
async def list_slots(
    location_id: uuid.UUID,
    slot_type: str | None = None,
    ctx: AuthContext = Depends(require_permissions("slots:read")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    enforce_location_scope(ctx, location_id)
    stmt = select(ParkingSlot).where(ParkingSlot.organization_id == org_id, ParkingSlot.location_id == location_id)
    if slot_type:
        stmt = stmt.where(ParkingSlot.slot_type == slot_type)
    stmt = stmt.order_by(ParkingSlot.slot_number.asc())
    rows = (await db.execute(stmt)).scalars().all()
    return list(rows)


@router.post("/slots", response_model=SlotOut, status_code=201)
async def create_slot(
    payload: SlotCreate,
    ctx: AuthContext = Depends(require_permissions("slots:write")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    enforce_location_scope(ctx, payload.location_id)
    slot = ParkingSlot(organization_id=org_id, **payload.model_dump())
    db.add(slot)
    await db.commit()
    await db.refresh(slot)
    return slot


@router.patch("/slots/{slot_id}", response_model=SlotOut)
async def update_slot(
    slot_id: uuid.UUID,
    payload: SlotUpdate,
    ctx: AuthContext = Depends(require_permissions("slots:write")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    slot = (
        await db.execute(
            select(ParkingSlot).where(ParkingSlot.id == slot_id, ParkingSlot.organization_id == org_id)
        )
    ).scalar_one_or_none()
    if not slot:
        raise NotFoundException("Slot not found")
    enforce_location_scope(ctx, slot.location_id)
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(slot, k, v)
    await db.commit()
    await db.refresh(slot)
    return slot


@router.get("/locations/{location_id}/availability", response_model=list[SlotOut])
async def search_availability(
    location_id: uuid.UUID,
    start_time: datetime = Query(...),
    end_time: datetime = Query(...),
    slot_type: str | None = None,
    ctx: AuthContext = Depends(require_permissions("slots:read")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    enforce_location_scope(ctx, location_id)

    booked_subq = select(Reservation.slot_id).where(
        and_(
            Reservation.organization_id == org_id,
            Reservation.location_id == location_id,
            Reservation.status.in_(ACTIVE_BOOKING_STATUSES),
            Reservation.start_time < end_time,
            Reservation.end_time > start_time,
        )
    )

    stmt = select(ParkingSlot).where(
        ParkingSlot.organization_id == org_id,
        ParkingSlot.location_id == location_id,
        ParkingSlot.is_active.is_(True),
        ParkingSlot.occupancy_status != "MAINTENANCE",
        ~ParkingSlot.id.in_(booked_subq),
    )
    if slot_type:
        stmt = stmt.where(ParkingSlot.slot_type == slot_type)
    rows = (await db.execute(stmt.order_by(ParkingSlot.slot_number.asc()))).scalars().all()
    return list(rows)


@router.get("/pricing-policies", response_model=list[PricingPolicyOut])
async def list_pricing_policies(
    ctx: AuthContext = Depends(require_permissions("pricing:read")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    rows = (
        await db.execute(select(PricingPolicy).where(PricingPolicy.organization_id == org_id))
    ).scalars().all()
    return list(rows)


@router.post("/pricing-policies", response_model=PricingPolicyOut, status_code=201)
async def create_pricing_policy(
    payload: PricingPolicyCreate,
    ctx: AuthContext = Depends(require_permissions("pricing:write")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    policy = PricingPolicy(organization_id=org_id, **payload.model_dump())
    db.add(policy)
    await db.commit()
    await db.refresh(policy)
    return policy


@router.post("/quote", response_model=PriceQuoteResponse)
async def get_price_quote(
    payload: PriceQuoteRequest,
    ctx: AuthContext = Depends(require_permissions("slots:read")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    slot = (
        await db.execute(
            select(ParkingSlot).where(
                ParkingSlot.id == payload.slot_id,
                ParkingSlot.organization_id == org_id,
            )
        )
    ).scalar_one_or_none()
    if not slot:
        raise NotFoundException("Slot not found")
    hours, amount, policy_name = await calculate_booking_quote(
        db, org_id, slot, payload.start_time, payload.end_time
    )
    return PriceQuoteResponse(
        slot_id=slot.id,
        duration_hours=hours,
        base_rate=slot.base_hourly_rate,
        estimated_amount=amount,
        applied_policy_name=policy_name,
    )


@router.get("/vehicles", response_model=list[VehicleOut])
async def list_vehicles(
    ctx: AuthContext = Depends(require_permissions("vehicles:read")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    stmt = select(Vehicle).where(Vehicle.organization_id == org_id)
    if ctx.role == UserRole.CUSTOMER.value:
        stmt = stmt.where(Vehicle.user_id == ctx.user.id)
    rows = (await db.execute(stmt)).scalars().all()
    return list(rows)


@router.post("/vehicles", response_model=VehicleOut, status_code=201)
async def create_vehicle(
    payload: VehicleCreate,
    ctx: AuthContext = Depends(require_permissions("vehicles:write")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    vehicle = Vehicle(
        organization_id=org_id,
        user_id=ctx.user.id,
        license_plate=payload.license_plate.upper().strip(),
        vehicle_type=payload.vehicle_type,
        make_model=payload.make_model,
        color=payload.color,
    )
    db.add(vehicle)
    await db.commit()
    await db.refresh(vehicle)
    return vehicle
