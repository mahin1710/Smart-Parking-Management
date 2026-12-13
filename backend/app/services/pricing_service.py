import math
import uuid
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from zoneinfo import ZoneInfo
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.organization import Organization
from app.models.parking import ParkingSlot, PricingPolicy


async def get_applicable_policy(
    db: AsyncSession,
    organization_id: uuid.UUID,
    location_id: uuid.UUID,
    slot_type: str,
) -> PricingPolicy | None:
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


async def calculate_itemized_quote(
    db: AsyncSession,
    organization_id: uuid.UUID,
    slot: ParkingSlot,
    start_time: datetime,
    end_time: datetime,
) -> dict:
    total_seconds = max((end_time - start_time).total_seconds(), 1800)  # minimum 30 min billable
    hours = Decimal(str(math.ceil(total_seconds / 1800) * 0.5))

    org = (await db.execute(select(Organization).where(Organization.id == organization_id))).scalar_one_or_none()
    org_settings = (org.settings_json if org and isinstance(org.settings_json, dict) else {}) or {}
    currency = org.currency if org else "BDT"
    tz_name = org.timezone if org else "Asia/Dhaka"

    policy = await get_applicable_policy(db, organization_id, slot.location_id, slot.slot_type)
    base_rate = policy.base_hourly_rate if policy else slot.base_hourly_rate

    start_utc = start_time if start_time.tzinfo else start_time.replace(tzinfo=timezone.utc)
    try:
        local_start = start_utc.astimezone(ZoneInfo(tz_name))
    except Exception:
        local_start = start_utc

    base_charge = (base_rate * hours).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    peak_surcharge = Decimal("0.00")
    weekend_surcharge = Decimal("0.00")

    if policy:
        if policy.peak_start_hour <= local_start.hour < policy.peak_end_hour and policy.peak_multiplier > Decimal("1.00"):
            peak_surcharge = (base_charge * (policy.peak_multiplier - Decimal("1.00"))).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
        if local_start.weekday() in (4, 5) and policy.weekend_multiplier > Decimal("1.00"):
            weekend_surcharge = (base_charge * (policy.weekend_multiplier - Decimal("1.00"))).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )

    ev_charging_fee = Decimal("0.00")
    if slot.slot_type == "EV_CHARGING":
        ev_rate = Decimal(str(org_settings.get("ev_charging_fee_per_hour", "30.00")))
        ev_charging_fee = (ev_rate * hours).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    subtotal = base_charge + peak_surcharge + weekend_surcharge + ev_charging_fee
    if policy and policy.daily_max_cap is not None:
        days = max(Decimal("1"), (hours / Decimal("24")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        cap = policy.daily_max_cap * days
        if subtotal > cap:
            subtotal = cap

    service_fee_pct = Decimal(str(org_settings.get("service_fee_pct", "0.00")))
    tax_rate_pct = Decimal(str(org_settings.get("tax_rate_pct", "0.00")))
    service_fee = (subtotal * service_fee_pct / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    tax_amount = ((subtotal + service_fee) * tax_rate_pct / Decimal("100")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    total_amount = (subtotal + service_fee + tax_amount).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    line_items = [{"label": f"Base Parking ({hours}h @ {base_rate}/hr)", "amount": str(base_charge)}]
    if peak_surcharge > 0:
        line_items.append({"label": "Peak Hour Surcharge", "amount": str(peak_surcharge)})
    if weekend_surcharge > 0:
        line_items.append({"label": "Weekend Surcharge", "amount": str(weekend_surcharge)})
    if ev_charging_fee > 0:
        line_items.append({"label": "EV Charging Fee", "amount": str(ev_charging_fee)})
    if service_fee > 0:
        line_items.append({"label": f"Service Fee ({service_fee_pct}%)", "amount": str(service_fee)})
    if tax_amount > 0:
        line_items.append({"label": f"Tax / VAT ({tax_rate_pct}%)", "amount": str(tax_amount)})

    return {
        "duration_hours": hours,
        "base_rate": base_rate,
        "base_charge": base_charge,
        "peak_surcharge": peak_surcharge,
        "weekend_surcharge": weekend_surcharge,
        "ev_charging_fee": ev_charging_fee,
        "service_fee": service_fee,
        "tax_amount": tax_amount,
        "estimated_amount": total_amount,
        "currency": currency,
        "applied_policy_name": policy.name if policy else None,
        "line_items": line_items,
    }


async def calculate_booking_quote(
    db: AsyncSession,
    organization_id: uuid.UUID,
    slot: ParkingSlot,
    start_time: datetime,
    end_time: datetime,
) -> tuple[Decimal, Decimal, str | None]:
    q = await calculate_itemized_quote(db, organization_id, slot, start_time, end_time)
    return q["duration_hours"], q["estimated_amount"], q["applied_policy_name"]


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
