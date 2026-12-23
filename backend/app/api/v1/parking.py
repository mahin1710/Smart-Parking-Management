import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Query
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, enforce_location_scope, require_permissions, require_tenant_id
from app.core.exceptions import BadRequestException, ConflictException, NotFoundException
from app.db.session import get_db
from app.services.subscription_service import enforce_subscription_quota
from app.models.enums import OccupancyStatus, ReservationStatus, SlotType, UserRole
from app.models.parking import (
    ParkingFloor,
    ParkingLocation,
    ParkingSlot,
    ParkingZone,
    PricingPolicy,
)
from app.models.reservation import GateAccessLog, Reservation, Vehicle
from app.schemas.common import PaginatedResponse
from app.schemas.parking import (
    CategoryItem,
    FloorCreate,
    FloorOut,
    LocationCreate,
    LocationOut,
    LocationUpdate,
    ParkingCategoriesOut,
    PriceQuoteRequest,
    PriceQuoteResponse,
    PricingPolicyCreate,
    PricingPolicyOut,
    PricingPolicyUpdate,
    SlotCreate,
    SlotDetailOut,
    SlotHistoryOut,
    SlotOut,
    SlotUpdate,
    VehicleCreate,
    VehicleOut,
    ZoneCreate,
    ZoneOut,
)
from app.services.pricing_service import calculate_itemized_quote

router = APIRouter(prefix="/parking", tags=["Parking Topology & Pricing"])

ACTIVE_BOOKING_STATUSES = [
    ReservationStatus.HELD.value,
    ReservationStatus.PAYMENT_PENDING.value,
    ReservationStatus.RESERVED.value,
    ReservationStatus.OCCUPIED.value,
]


@router.get("/categories", response_model=ParkingCategoriesOut)
async def get_parking_categories(
    ctx: AuthContext = Depends(require_permissions("locations:read")),
):
    slot_cats = [
        CategoryItem(code=st.value, label=st.value.replace("_", " ").title())
        for st in SlotType
    ]
    vehicle_cats = [
        CategoryItem(code=st.value, label=st.value.replace("_", " ").title())
        for st in SlotType
        if st != SlotType.ACCESSIBLE
    ]
    return ParkingCategoriesOut(slot_categories=slot_cats, vehicle_categories=vehicle_cats)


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
    await enforce_subscription_quota(db, org_id, "locations")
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


@router.patch("/locations/{location_id}", response_model=LocationOut)
async def update_location(
    location_id: uuid.UUID,
    payload: LocationUpdate,
    ctx: AuthContext = Depends(require_permissions("locations:write")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    enforce_location_scope(ctx, location_id)
    loc = (
        await db.execute(
            select(ParkingLocation).where(
                ParkingLocation.id == location_id,
                ParkingLocation.organization_id == org_id,
            )
        )
    ).scalar_one_or_none()
    if not loc:
        raise NotFoundException("Parking location not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(loc, k, v)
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
    await enforce_subscription_quota(db, org_id, "slots")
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
    await enforce_subscription_quota(db, org_id, "slots")
    floor = (
        await db.execute(
            select(ParkingFloor).where(
                ParkingFloor.id == payload.floor_id,
                ParkingFloor.location_id == payload.location_id,
                ParkingFloor.organization_id == org_id,
            )
        )
    ).scalar_one_or_none()
    if not floor:
        raise BadRequestException("Floor does not belong to the specified location")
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


@router.get("/locations/{location_id}/slots/paged", response_model=PaginatedResponse[SlotDetailOut])
async def list_slots_paginated(
    location_id: uuid.UUID,
    floor_id: uuid.UUID | None = None,
    zone_id: uuid.UUID | None = None,
    slot_type: str | None = None,
    status: str | None = None,
    is_active: bool | None = None,
    search: str | None = None,
    sort_by: str = Query(default="slot_number", pattern="^(slot_number|slot_type|base_hourly_rate|occupancy_status)$"),
    sort_order: str = Query(default="asc", pattern="^(asc|desc)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=48, ge=1, le=200),
    ctx: AuthContext = Depends(require_permissions("slots:read")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    enforce_location_scope(ctx, location_id)

    stmt = select(ParkingSlot).where(
        ParkingSlot.organization_id == org_id,
        ParkingSlot.location_id == location_id,
    )
    if floor_id:
        stmt = stmt.where(ParkingSlot.floor_id == floor_id)
    if zone_id:
        stmt = stmt.where(ParkingSlot.zone_id == zone_id)
    if slot_type:
        stmt = stmt.where(ParkingSlot.slot_type == slot_type)
    if is_active is not None:
        stmt = stmt.where(ParkingSlot.is_active.is_(is_active))
    if search:
        stmt = stmt.where(ParkingSlot.slot_number.ilike(f"%{search.strip()}%"))

    sort_col = getattr(ParkingSlot, sort_by)
    stmt = stmt.order_by(sort_col.asc() if sort_order == "asc" else sort_col.desc())
    all_slots = list((await db.execute(stmt)).scalars().all())

    # Fetch floor, zone, and policy lookup maps
    floors_map = {
        f.id: f.name
        for f in (await db.execute(select(ParkingFloor).where(ParkingFloor.location_id == location_id))).scalars().all()
    }
    zones_map = {
        z.id: z.name
        for z in (await db.execute(select(ParkingZone).where(ParkingZone.location_id == location_id))).scalars().all()
    }
    policies_map = {
        p.id: p.name
        for p in (await db.execute(select(PricingPolicy).where(PricingPolicy.organization_id == org_id))).scalars().all()
    }

    now = datetime.now(timezone.utc)
    active_res = (
        await db.execute(
            select(Reservation).where(
                Reservation.organization_id == org_id,
                Reservation.location_id == location_id,
                Reservation.status.in_(ACTIVE_BOOKING_STATUSES),
            )
        )
    ).scalars().all()

    slot_res_status: dict[uuid.UUID, str] = {}
    for r in active_res:
        # Prioritize OCCUPIED > RESERVED > HELD/PAYMENT_PENDING
        st = r.status
        start = r.start_time if r.start_time.tzinfo else r.start_time.replace(tzinfo=timezone.utc)
        end = r.end_time if r.end_time.tzinfo else r.end_time.replace(tzinfo=timezone.utc)
        if st == ReservationStatus.OCCUPIED.value or (start <= now <= end):
            prev = slot_res_status.get(r.slot_id)
            if prev != ReservationStatus.OCCUPIED.value:
                slot_res_status[r.slot_id] = st
        elif r.slot_id not in slot_res_status:
            slot_res_status[r.slot_id] = st

    enriched: list[SlotDetailOut] = []
    for s in all_slots:
        res_st = slot_res_status.get(s.id)
        if not s.is_active or s.occupancy_status == OccupancyStatus.MAINTENANCE.value:
            eff = "INACTIVE"
        elif s.occupancy_status == OccupancyStatus.OCCUPIED.value or res_st == ReservationStatus.OCCUPIED.value:
            eff = "OCCUPIED"
        elif res_st == ReservationStatus.RESERVED.value:
            eff = "RESERVED"
        elif res_st in {ReservationStatus.HELD.value, ReservationStatus.PAYMENT_PENDING.value}:
            eff = "HELD"
        else:
            eff = "AVAILABLE"

        if status and eff != status:
            continue

        enriched.append(
            SlotDetailOut(
                id=s.id,
                organization_id=s.organization_id,
                location_id=s.location_id,
                floor_id=s.floor_id,
                zone_id=s.zone_id,
                slot_number=s.slot_number,
                slot_type=s.slot_type,
                base_hourly_rate=s.base_hourly_rate,
                occupancy_status=s.occupancy_status,
                is_active=s.is_active,
                pricing_policy_id=s.pricing_policy_id,
                sensor_device_id=s.sensor_device_id,
                reservation_status=res_st,
                effective_status=eff,
                floor_name=floors_map.get(s.floor_id),
                zone_name=zones_map.get(s.zone_id),
                pricing_policy_name=policies_map.get(s.pricing_policy_id) if s.pricing_policy_id else None,
            )
        )

    total = len(enriched)
    start_idx = (page - 1) * page_size
    items = enriched[start_idx : start_idx + page_size]
    return PaginatedResponse[SlotDetailOut](items=items, total=total, page=page, page_size=page_size)


@router.post("/slots", response_model=SlotOut, status_code=201)
async def create_slot(
    payload: SlotCreate,
    ctx: AuthContext = Depends(require_permissions("slots:write")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    enforce_location_scope(ctx, payload.location_id)
    await enforce_subscription_quota(db, org_id, "slots")
    if payload.slot_type not in {st.value for st in SlotType}:
        raise BadRequestException(f"Invalid slot category: {payload.slot_type}")
    existing = (
        await db.execute(
            select(ParkingSlot).where(
                ParkingSlot.location_id == payload.location_id,
                ParkingSlot.slot_number == payload.slot_number.strip(),
            )
        )
    ).scalar_one_or_none()
    if existing:
        raise ConflictException(f"Slot '{payload.slot_number}' already exists at this location")
    slot = ParkingSlot(organization_id=org_id, **{**payload.model_dump(), "slot_number": payload.slot_number.strip()})
    db.add(slot)
    await db.commit()
    await db.refresh(slot)
    return slot


@router.get("/slots/{slot_id}/history", response_model=SlotHistoryOut)
async def get_slot_history(
    slot_id: uuid.UUID,
    ctx: AuthContext = Depends(require_permissions("slots:read")),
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

    reservations = (
        await db.execute(
            select(Reservation)
            .where(Reservation.slot_id == slot_id, Reservation.organization_id == org_id)
            .order_by(Reservation.created_at.desc())
            .limit(20)
        )
    ).scalars().all()
    res_ids = [r.id for r in reservations]
    gate_events = []
    if res_ids:
        gate_events = (
            await db.execute(
                select(GateAccessLog)
                .where(GateAccessLog.organization_id == org_id, GateAccessLog.reservation_id.in_(res_ids))
                .order_by(GateAccessLog.created_at.desc())
                .limit(30)
            )
        ).scalars().all()

    return SlotHistoryOut(
        slot_id=slot.id,
        slot_number=slot.slot_number,
        reservations=list(reservations),
        gate_events=list(gate_events),
    )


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
    if payload.slot_type is not None and payload.slot_type not in {st.value for st in SlotType}:
        raise BadRequestException(f"Invalid slot category: {payload.slot_type}")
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
    floor_id: uuid.UUID | None = None,
    zone_id: uuid.UUID | None = None,
    ctx: AuthContext = Depends(require_permissions("slots:read")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    enforce_location_scope(ctx, location_id)
    if end_time <= start_time:
        raise BadRequestException("end_time must be after start_time")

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
    if floor_id:
        stmt = stmt.where(ParkingSlot.floor_id == floor_id)
    if zone_id:
        stmt = stmt.where(ParkingSlot.zone_id == zone_id)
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


@router.patch("/pricing-policies/{policy_id}", response_model=PricingPolicyOut)
async def update_pricing_policy(
    policy_id: uuid.UUID,
    payload: PricingPolicyUpdate,
    ctx: AuthContext = Depends(require_permissions("pricing:write")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    policy = (
        await db.execute(
            select(PricingPolicy).where(PricingPolicy.id == policy_id, PricingPolicy.organization_id == org_id)
        )
    ).scalar_one_or_none()
    if not policy:
        raise NotFoundException("Pricing policy not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(policy, k, v)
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
    quote = await calculate_itemized_quote(
        db, org_id, slot, payload.start_time, payload.end_time
    )
    return PriceQuoteResponse(slot_id=slot.id, **quote)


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
