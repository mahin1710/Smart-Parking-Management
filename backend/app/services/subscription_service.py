from datetime import datetime, timedelta, timezone
from decimal import Decimal
import secrets
import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    BadRequestException,
    ConflictException,
    ForbiddenException,
    NotFoundException,
)
from app.core.security import hash_password
from app.models.auth import OrganizationMembership, User
from app.models.enums import (
    BusinessVerificationStatus,
    InvoiceStatus,
    OrganizationStatus,
    SubscriptionStatus,
    UserRole,
)
from app.models.hardware import HardwareDevice
from app.models.organization import (
    Organization,
    Subscription,
    SubscriptionInvoice,
    SubscriptionPlan,
)
from app.models.parking import ParkingLocation, ParkingSlot


def _generate_invoice_number(org_slug: str) -> str:
    prefix = "".join(ch for ch in org_slug.upper() if ch.isalnum())[:6] or "ORG"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    suffix = secrets.token_hex(3).upper()
    return f"INV-{prefix}-{stamp}-{suffix}"


async def get_latest_subscription(db: AsyncSession, organization_id: uuid.UUID) -> Subscription | None:
    res = await db.execute(
        select(Subscription)
        .where(Subscription.organization_id == organization_id)
        .order_by(Subscription.created_at.desc())
        .limit(1)
    )
    return res.scalar_one_or_none()


async def get_effective_limits(db: AsyncSession, organization_id: uuid.UUID) -> dict[str, int]:
    org_res = await db.execute(select(Organization).where(Organization.id == organization_id))
    org = org_res.scalar_one_or_none()
    if not org:
        raise NotFoundException("Organization not found", code="ORG_NOT_FOUND")

    sub = await get_latest_subscription(db, organization_id)
    plan_id = sub.plan_id if sub else org.plan_id
    plan: SubscriptionPlan | None = None
    if plan_id:
        plan_res = await db.execute(select(SubscriptionPlan).where(SubscriptionPlan.id == plan_id))
        plan = plan_res.scalar_one_or_none()

    base = {
        "max_locations": plan.max_locations if plan else 1,
        "max_slots": plan.max_slots if plan else 50,
        "max_staff": plan.max_staff if plan else 3,
        "max_devices": plan.max_devices if plan else 4,
    }
    if sub and sub.custom_limits_json:
        for key in ("max_locations", "max_slots", "max_staff", "max_devices"):
            val = sub.custom_limits_json.get(key)
            if isinstance(val, int) and val > 0:
                base[key] = val
    return base


async def get_usage_counts(db: AsyncSession, organization_id: uuid.UUID) -> dict[str, int]:
    loc_count = (
        await db.execute(
            select(func.count(ParkingLocation.id)).where(ParkingLocation.organization_id == organization_id)
        )
    ).scalar_one()

    slot_count = (
        await db.execute(
            select(func.count(ParkingSlot.id))
            .join(ParkingLocation, ParkingSlot.location_id == ParkingLocation.id)
            .where(ParkingLocation.organization_id == organization_id)
        )
    ).scalar_one()

    staff_count = (
        await db.execute(
            select(func.count(OrganizationMembership.id)).where(
                OrganizationMembership.organization_id == organization_id,
                OrganizationMembership.role != UserRole.CUSTOMER.value,
                OrganizationMembership.is_active.is_(True),
            )
        )
    ).scalar_one()

    device_count = (
        await db.execute(
            select(func.count(HardwareDevice.id)).where(HardwareDevice.organization_id == organization_id)
        )
    ).scalar_one()

    return {
        "locations": int(loc_count or 0),
        "slots": int(slot_count or 0),
        "staff": int(staff_count or 0),
        "devices": int(device_count or 0),
    }


async def enforce_subscription_quota(
    db: AsyncSession, organization_id: uuid.UUID, resource_type: str
) -> None:
    """Enforce subscription active state and resource quota without deleting existing data."""
    org_res = await db.execute(select(Organization).where(Organization.id == organization_id))
    org = org_res.scalar_one_or_none()
    if not org:
        raise NotFoundException("Organization not found", code="ORG_NOT_FOUND")

    if org.status == OrganizationStatus.SUSPENDED.value:
        raise ForbiddenException(
            "Organization is suspended. Existing data is preserved; contact platform support.",
            code="ORGANIZATION_SUSPENDED",
        )

    sub = await get_latest_subscription(db, organization_id)
    now = datetime.now(timezone.utc)
    if sub:
        # Auto-expire if period elapsed cleanly without deleting any data
        period_end = sub.current_period_end
        if period_end.tzinfo is None:
            period_end = period_end.replace(tzinfo=timezone.utc)
        if sub.status in (SubscriptionStatus.TRIAL.value, SubscriptionStatus.ACTIVE.value) and period_end < now:
            sub.status = SubscriptionStatus.EXPIRED.value
            await db.flush()

        if sub.status in (SubscriptionStatus.EXPIRED.value, SubscriptionStatus.CANCELLED.value):
            raise ForbiddenException(
                f"Subscription is {sub.status}. Renew or activate a plan to create new {resource_type}. Existing data is preserved.",
                code="SUBSCRIPTION_INACTIVE",
            )

    limits = await get_effective_limits(db, organization_id)
    usage = await get_usage_counts(db, organization_id)

    mapping = {
        "locations": ("locations", "max_locations", "parking locations"),
        "slots": ("slots", "max_slots", "parking slots"),
        "staff": ("staff", "max_staff", "staff accounts"),
        "devices": ("devices", "max_devices", "hardware devices"),
    }
    if resource_type not in mapping:
        raise BadRequestException(f"Unknown quota resource type: {resource_type}")

    usage_key, limit_key, label = mapping[resource_type]
    if usage[usage_key] >= limits[limit_key]:
        raise ForbiddenException(
            f"Subscription limit reached for {label} ({usage[usage_key]}/{limits[limit_key]}). Upgrade your plan to add more.",
            code="SUBSCRIPTION_QUOTA_EXCEEDED",
        )


async def register_business_onboarding(
    db: AsyncSession,
    *,
    business_name: str,
    slug: str,
    owner_full_name: str,
    owner_email: str,
    owner_password: str,
    plan_code: str = "STARTER",
    legal_name: str | None = None,
    registration_number: str | None = None,
    tax_id: str | None = None,
    contact_email: str | None = None,
    contact_phone: str | None = None,
    address: str | None = None,
    city: str | None = None,
    country: str = "Bangladesh",
    timezone_str: str = "Asia/Dhaka",
    currency: str = "BDT",
    start_trial: bool = True,
) -> tuple[Organization, User, Subscription, SubscriptionInvoice]:
    existing_slug = await db.execute(select(Organization).where(Organization.slug == slug))
    if existing_slug.scalar_one_or_none():
        raise ConflictException("Organization slug already exists", code="SLUG_EXISTS")

    existing_user = await db.execute(select(User).where(User.email == owner_email.lower()))
    if existing_user.scalar_one_or_none():
        raise ConflictException("Owner email is already registered", code="EMAIL_EXISTS")

    plan_res = await db.execute(
        select(SubscriptionPlan).where(
            SubscriptionPlan.code == plan_code.upper(),
            SubscriptionPlan.is_active.is_(True),
        )
    )
    plan = plan_res.scalar_one_or_none()
    if not plan:
        raise NotFoundException(f"Active subscription plan '{plan_code}' not found", code="PLAN_NOT_FOUND")

    now = datetime.now(timezone.utc)
    is_trial = start_trial and plan.trial_days > 0

    org = Organization(
        name=business_name,
        slug=slug.lower(),
        plan_id=plan.id,
        status=OrganizationStatus.TRIAL.value if is_trial else OrganizationStatus.ACTIVE.value,
        timezone=timezone_str,
        currency=currency,
        legal_name=legal_name or business_name,
        registration_number=registration_number,
        tax_id=tax_id,
        contact_email=contact_email or owner_email.lower(),
        contact_phone=contact_phone,
        address=address,
        city=city,
        country=country,
        verification_status=BusinessVerificationStatus.PENDING.value,
    )
    db.add(org)
    await db.flush()

    owner = User(
        email=owner_email.lower(),
        password_hash=hash_password(owner_password),
        full_name=owner_full_name,
        phone=contact_phone,
        is_active=True,
        is_super_admin=False,
    )
    db.add(owner)
    await db.flush()

    membership = OrganizationMembership(
        organization_id=org.id,
        user_id=owner.id,
        role=UserRole.PARKING_BUSINESS_OWNER.value,
        is_active=True,
    )
    db.add(membership)

    if is_trial:
        period_end = now + timedelta(days=plan.trial_days)
        sub = Subscription(
            organization_id=org.id,
            plan_id=plan.id,
            status=SubscriptionStatus.TRIAL.value,
            trial_ends_at=period_end,
            current_period_start=now,
            current_period_end=period_end,
            auto_renew=True,
        )
    else:
        period_end = now + timedelta(days=30)
        sub = Subscription(
            organization_id=org.id,
            plan_id=plan.id,
            status=SubscriptionStatus.ACTIVE.value,
            trial_ends_at=None,
            current_period_start=now,
            current_period_end=period_end,
            auto_renew=True,
        )
    db.add(sub)
    await db.flush()

    invoice = SubscriptionInvoice(
        organization_id=org.id,
        subscription_id=sub.id,
        plan_id=plan.id,
        invoice_number=_generate_invoice_number(org.slug),
        amount=Decimal("0.00") if is_trial else plan.monthly_price,
        currency=org.currency,
        status=InvoiceStatus.PAID.value if is_trial else InvoiceStatus.ISSUED.value,
        billing_period_start=now,
        billing_period_end=period_end,
        due_at=now + timedelta(days=7),
        paid_at=now if is_trial else None,
        notes=f"{plan.name} {plan.trial_days}-day free trial" if is_trial else f"{plan.name} initial billing cycle",
    )
    db.add(invoice)
    await db.flush()

    return org, owner, sub, invoice


async def activate_subscription(
    db: AsyncSession,
    organization_id: uuid.UUID,
    *,
    plan_id: uuid.UUID | None = None,
    gateway_ref: str | None = None,
) -> tuple[Subscription, SubscriptionInvoice]:
    org_res = await db.execute(select(Organization).where(Organization.id == organization_id))
    org = org_res.scalar_one_or_none()
    if not org:
        raise NotFoundException("Organization not found", code="ORG_NOT_FOUND")

    sub = await get_latest_subscription(db, organization_id)
    target_plan_id = plan_id or (sub.plan_id if sub else org.plan_id)
    if not target_plan_id:
        raise BadRequestException("No subscription plan selected", code="PLAN_REQUIRED")

    plan_res = await db.execute(select(SubscriptionPlan).where(SubscriptionPlan.id == target_plan_id))
    plan = plan_res.scalar_one_or_none()
    if not plan:
        raise NotFoundException("Subscription plan not found", code="PLAN_NOT_FOUND")

    now = datetime.now(timezone.utc)
    period_end = now + timedelta(days=30)

    if not sub:
        sub = Subscription(
            organization_id=org.id,
            plan_id=plan.id,
            status=SubscriptionStatus.ACTIVE.value,
            current_period_start=now,
            current_period_end=period_end,
            auto_renew=True,
        )
        db.add(sub)
        await db.flush()
    else:
        sub.plan_id = plan.id
        sub.status = SubscriptionStatus.ACTIVE.value
        sub.current_period_start = now
        sub.current_period_end = period_end
        sub.cancelled_at = None

    org.plan_id = plan.id
    org.status = OrganizationStatus.ACTIVE.value

    invoice = SubscriptionInvoice(
        organization_id=org.id,
        subscription_id=sub.id,
        plan_id=plan.id,
        invoice_number=_generate_invoice_number(org.slug),
        amount=plan.monthly_price,
        currency=org.currency,
        status=InvoiceStatus.PAID.value,
        billing_period_start=now,
        billing_period_end=period_end,
        due_at=now,
        paid_at=now,
        gateway_ref=gateway_ref or f"MANUAL-{secrets.token_hex(4).upper()}",
        notes=f"Subscription activated on {plan.name} plan",
    )
    db.add(invoice)
    await db.flush()
    return sub, invoice


async def renew_subscription(
    db: AsyncSession,
    organization_id: uuid.UUID,
    *,
    months: int = 1,
    gateway_ref: str | None = None,
) -> tuple[Subscription, SubscriptionInvoice]:
    if months < 1 or months > 24:
        raise BadRequestException("Renewal months must be between 1 and 24")

    org_res = await db.execute(select(Organization).where(Organization.id == organization_id))
    org = org_res.scalar_one_or_none()
    if not org:
        raise NotFoundException("Organization not found", code="ORG_NOT_FOUND")

    sub = await get_latest_subscription(db, organization_id)
    if not sub:
        raise NotFoundException("No subscription found for organization", code="SUBSCRIPTION_NOT_FOUND")

    plan_res = await db.execute(select(SubscriptionPlan).where(SubscriptionPlan.id == sub.plan_id))
    plan = plan_res.scalar_one()

    now = datetime.now(timezone.utc)
    period_end = sub.current_period_end
    if period_end.tzinfo is None:
        period_end = period_end.replace(tzinfo=timezone.utc)

    start_from = period_end if (sub.status == SubscriptionStatus.ACTIVE.value and period_end > now) else now
    new_end = start_from + timedelta(days=30 * months)

    sub.status = SubscriptionStatus.ACTIVE.value
    sub.current_period_start = start_from
    sub.current_period_end = new_end
    sub.cancelled_at = None
    org.status = OrganizationStatus.ACTIVE.value

    invoice = SubscriptionInvoice(
        organization_id=org.id,
        subscription_id=sub.id,
        plan_id=plan.id,
        invoice_number=_generate_invoice_number(org.slug),
        amount=plan.monthly_price * Decimal(months),
        currency=org.currency,
        status=InvoiceStatus.PAID.value,
        billing_period_start=start_from,
        billing_period_end=new_end,
        due_at=now,
        paid_at=now,
        gateway_ref=gateway_ref or f"REN-{secrets.token_hex(4).upper()}",
        notes=f"Renewed {plan.name} plan for {months} month(s)",
    )
    db.add(invoice)
    await db.flush()
    return sub, invoice


async def change_subscription_plan(
    db: AsyncSession,
    organization_id: uuid.UUID,
    *,
    new_plan_id: uuid.UUID,
    custom_limits_json: dict | None = None,
    gateway_ref: str | None = None,
) -> tuple[Subscription, SubscriptionInvoice | None]:
    """Upgrade or downgrade an organization's plan without deleting any business data."""
    org_res = await db.execute(select(Organization).where(Organization.id == organization_id))
    org = org_res.scalar_one_or_none()
    if not org:
        raise NotFoundException("Organization not found", code="ORG_NOT_FOUND")

    new_plan_res = await db.execute(select(SubscriptionPlan).where(SubscriptionPlan.id == new_plan_id))
    new_plan = new_plan_res.scalar_one_or_none()
    if not new_plan or not new_plan.is_active:
        raise NotFoundException("Target subscription plan not found or inactive", code="PLAN_NOT_FOUND")

    sub = await get_latest_subscription(db, organization_id)
    now = datetime.now(timezone.utc)
    old_price = Decimal("0.00")

    if sub:
        old_plan_res = await db.execute(select(SubscriptionPlan).where(SubscriptionPlan.id == sub.plan_id))
        old_plan = old_plan_res.scalar_one_or_none()
        if old_plan:
            old_price = old_plan.monthly_price
        sub.plan_id = new_plan.id
        if custom_limits_json is not None:
            sub.custom_limits_json = custom_limits_json
        if sub.status in (SubscriptionStatus.EXPIRED.value, SubscriptionStatus.CANCELLED.value):
            sub.status = SubscriptionStatus.ACTIVE.value
            sub.current_period_start = now
            sub.current_period_end = now + timedelta(days=30)
    else:
        sub = Subscription(
            organization_id=org.id,
            plan_id=new_plan.id,
            status=SubscriptionStatus.ACTIVE.value,
            current_period_start=now,
            current_period_end=now + timedelta(days=30),
            auto_renew=True,
            custom_limits_json=custom_limits_json or {},
        )
        db.add(sub)
        await db.flush()

    org.plan_id = new_plan.id
    if org.status == OrganizationStatus.TRIAL.value and new_plan.monthly_price > Decimal("0.00"):
        org.status = OrganizationStatus.ACTIVE.value
        sub.status = SubscriptionStatus.ACTIVE.value

    invoice: SubscriptionInvoice | None = None
    delta = new_plan.monthly_price - old_price
    if delta > Decimal("0.00"):
        invoice = SubscriptionInvoice(
            organization_id=org.id,
            subscription_id=sub.id,
            plan_id=new_plan.id,
            invoice_number=_generate_invoice_number(org.slug),
            amount=delta,
            currency=org.currency,
            status=InvoiceStatus.PAID.value,
            billing_period_start=sub.current_period_start,
            billing_period_end=sub.current_period_end,
            due_at=now,
            paid_at=now,
            gateway_ref=gateway_ref or f"UPG-{secrets.token_hex(4).upper()}",
            notes=f"Plan upgrade to {new_plan.name} (existing business data preserved)",
        )
        db.add(invoice)
        await db.flush()

    return sub, invoice


async def expire_subscription(db: AsyncSession, organization_id: uuid.UUID) -> Subscription:
    sub = await get_latest_subscription(db, organization_id)
    if not sub:
        raise NotFoundException("No subscription found for organization", code="SUBSCRIPTION_NOT_FOUND")
    sub.status = SubscriptionStatus.EXPIRED.value
    sub.current_period_end = datetime.now(timezone.utc)
    await db.flush()
    return sub


async def update_business_verification(
    db: AsyncSession,
    organization_id: uuid.UUID,
    *,
    verification_status: BusinessVerificationStatus,
    notes: str | None = None,
) -> Organization:
    org_res = await db.execute(select(Organization).where(Organization.id == organization_id))
    org = org_res.scalar_one_or_none()
    if not org:
        raise NotFoundException("Organization not found", code="ORG_NOT_FOUND")

    org.verification_status = verification_status.value
    org.verification_notes = notes
    if verification_status == BusinessVerificationStatus.VERIFIED:
        org.verified_at = datetime.now(timezone.utc)
    await db.flush()
    return org
