import math
import uuid
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.parking import ParkingSlot, PricingPolicy


async def get_applicable_policy(
    db: AsyncSession,
    organization_id: uuid.UUID,
    location_id: uuid.UUID,
    slot_type: str,
) -> PricingPolicy | None:
    # Prefer location-specific policy over org-wide default
    rows = (
        await db.execute(
            select(PricingPolicy)
            .where(
                PricingPolicy.organization_id == organization_id,
                PricingPolicy.slot_type == slot_type,
                PricingPolicy.is_active.is_(True),
            )
            .order_by(PricingPolicy.location_id.desc(), PricingPolicy.priority.asc())
        )
    ).scalars().all()

    for p in rows:
        if p.location_id == location_id:
            return p
    for p in rows:
        if p.location_id is None:
            return p
    return None


async def calculate_booking_quote(
    db: AsyncSession,
    organization_id: uuid.UUID,
    slot: ParkingSlot,
    start_time: datetime,
    end_time: datetime,
) -> tuple[Decimal, Decimal, str | None]:
    total_seconds = max((end_time - start_time).total_seconds(), 1800)  # minimum 30 min billable
    hours = Decimal(str(math.ceil(total_seconds / 1800) * 0.5))

    policy = await get_applicable_policy(db, organization_id, slot.location_id, slot.slot_type)
    base_rate = policy.base_hourly_rate if policy else slot.base_hourly_rate
    multiplier = Decimal("1.00")

    start_utc = start_time if start_time.tzinfo else start_time.replace(tzinfo=timezone.utc)
    if policy:
        if policy.peak_start_hour <= start_utc.hour < policy.peak_end_hour:
            multiplier *= policy.peak_multiplier
        if start_utc.weekday() in (4, 5):  # Fri/Sat weekend in Bangladesh
            multiplier *= policy.weekend_multiplier

    amount = (base_rate * hours * multiplier).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if policy and policy.daily_max_cap is not None:
        days = max(Decimal("1"), (hours / Decimal("24")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        cap = policy.daily_max_cap * days
        if amount > cap:
            amount = cap

    return hours, amount, (policy.name if policy else None)


async def calculate_overstay_fee(
    db: AsyncSession,
    organization_id: uuid.UUID,
    slot: ParkingSlot,
    scheduled_end: datetime,
    actual_exit: datetime,
    org_grace_minutes: int = 15,
) -> Decimal:
    end_utc = scheduled_end if scheduled_end.tzinfo else scheduled_end.replace(tzinfo=timezone.utc)
    exit_utc = actual_exit if actual_exit.tzinfo else actual_exit.replace(tzinfo=timezone.utc)

    policy = await get_applicable_policy(db, organization_id, slot.location_id, slot.slot_type)
    grace = policy.grace_minutes if policy else org_grace_minutes

    overstay_seconds = (exit_utc - end_utc).total_seconds() - (grace * 60)
    if overstay_seconds <= 0:
        return Decimal("0.00")

    overstay_hours = Decimal(str(math.ceil(overstay_seconds / 3600)))
    overstay_rate = policy.overstay_hourly_rate if policy else (slot.base_hourly_rate * Decimal("1.5"))
    return (overstay_hours * overstay_rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
