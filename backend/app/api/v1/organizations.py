import uuid
from decimal import Decimal
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, require_permissions, require_tenant_id
from app.core.exceptions import ConflictException, ForbiddenException, NotFoundException
from app.core.security import hash_password
from app.db.session import get_db
from app.models.auth import OrganizationMembership, User
from app.models.enums import BusinessVerificationStatus, SubscriptionStatus, UserRole
from app.models.organization import (
    Organization,
    Subscription,
    SubscriptionInvoice,
    SubscriptionPlan,
)
from app.schemas.organization import (
    BusinessOnboardingRequest,
    BusinessOnboardingResponse,
    BusinessVerificationUpdateRequest,
    OrganizationCreate,
    OrganizationOut,
    OrganizationUpdate,
    OrgUserCreate,
    OrgUserOut,
    PlatformSubscriptionOverviewOut,
    PlatformTenantSubscriptionRow,
    SubscriptionActivateRequest,
    SubscriptionChangePlanRequest,
    SubscriptionInvoiceOut,
    SubscriptionOut,
    SubscriptionPlanCreate,
    SubscriptionPlanOut,
    SubscriptionPlanUpdate,
    SubscriptionRenewRequest,
    SubscriptionSummaryOut,
)
from app.services.audit_service import record_audit
from app.services.subscription_service import (
    activate_subscription,
    change_subscription_plan,
    enforce_subscription_quota,
    expire_subscription,
    get_effective_limits,
    get_latest_subscription,
    get_usage_counts,
    register_business_onboarding,
    renew_subscription,
    update_business_verification,
)

router = APIRouter(prefix="/organizations", tags=["Organizations & RBAC"])


@router.get("/plans", response_model=list[SubscriptionPlanOut])
async def list_subscription_plans(
    include_inactive: bool = Query(default=False),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(SubscriptionPlan)
    if not include_inactive:
        stmt = stmt.where(SubscriptionPlan.is_active.is_(True))
    rows = (await db.execute(stmt.order_by(SubscriptionPlan.monthly_price.asc()))).scalars().all()
    return list(rows)


@router.post("/plans", response_model=SubscriptionPlanOut, status_code=201)
async def create_subscription_plan(
    payload: SubscriptionPlanCreate,
    ctx: AuthContext = Depends(require_permissions("org:write")),
    db: AsyncSession = Depends(get_db),
):
    if not ctx.is_super_admin:
        raise ForbiddenException("Only Platform Super Admin can create subscription plans")
    existing = (
        await db.execute(select(SubscriptionPlan).where(SubscriptionPlan.code == payload.code))
    ).scalar_one_or_none()
    if existing:
        raise ConflictException("Plan code already exists")
    plan = SubscriptionPlan(**payload.model_dump())
    db.add(plan)
    await db.flush()
    await record_audit(
        db,
        action="PLAN_CREATED",
        resource_type="subscription_plan",
        resource_id=str(plan.id),
        actor_user_id=ctx.user.id,
        details={"code": plan.code, "monthly_price": str(plan.monthly_price)},
    )
    await db.commit()
    await db.refresh(plan)
    return plan


@router.patch("/plans/{plan_id}", response_model=SubscriptionPlanOut)
async def update_subscription_plan(
    plan_id: uuid.UUID,
    payload: SubscriptionPlanUpdate,
    ctx: AuthContext = Depends(require_permissions("org:write")),
    db: AsyncSession = Depends(get_db),
):
    if not ctx.is_super_admin:
        raise ForbiddenException("Only Platform Super Admin can update subscription plans")
    plan = (await db.execute(select(SubscriptionPlan).where(SubscriptionPlan.id == plan_id))).scalar_one_or_none()
    if not plan:
        raise NotFoundException("Subscription plan not found")
    for k, v in payload.model_dump(exclude_none=True).items():
        setattr(plan, k, v)
    await record_audit(
        db,
        action="PLAN_UPDATED",
        resource_type="subscription_plan",
        resource_id=str(plan.id),
        actor_user_id=ctx.user.id,
        details=payload.model_dump(exclude_none=True, mode="json"),
    )
    await db.commit()
    await db.refresh(plan)
    return plan


@router.post("/onboard", response_model=BusinessOnboardingResponse, status_code=201)
async def onboard_business(
    payload: BusinessOnboardingRequest,
    db: AsyncSession = Depends(get_db),
):
    org, owner, sub, invoice = await register_business_onboarding(
        db,
        business_name=payload.business_name,
        slug=payload.slug,
        owner_full_name=payload.owner_full_name,
        owner_email=payload.owner_email,
        owner_password=payload.owner_password,
        plan_code=payload.plan_code,
        legal_name=payload.legal_name,
        registration_number=payload.registration_number,
        tax_id=payload.tax_id,
        contact_email=payload.contact_email,
        contact_phone=payload.contact_phone,
        address=payload.address,
        city=payload.city,
        country=payload.country,
        timezone_str=payload.timezone,
        currency=payload.currency,
        start_trial=payload.start_trial,
    )
    await record_audit(
        db,
        action="BUSINESS_ONBOARDED",
        resource_type="organization",
        resource_id=str(org.id),
        organization_id=org.id,
        actor_user_id=owner.id,
        details={"plan_code": payload.plan_code, "start_trial": payload.start_trial},
    )
    await db.commit()
    await db.refresh(org)
    await db.refresh(sub)
    await db.refresh(invoice)
    return BusinessOnboardingResponse(
        organization=org,
        subscription=sub,
        invoice=invoice,
        owner_email=owner.email,
    )


@router.get("/public", response_model=list[OrganizationOut])
async def list_public_organizations(db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(Organization).where(Organization.status == "ACTIVE"))).scalars().all()
    return list(rows)


@router.get("", response_model=list[OrganizationOut])
async def list_organizations(
    ctx: AuthContext = Depends(require_permissions("org:read")),
    db: AsyncSession = Depends(get_db),
):
    if ctx.is_super_admin:
        rows = (await db.execute(select(Organization))).scalars().all()
        return list(rows)
    org_id = require_tenant_id(ctx)
    row = (await db.execute(select(Organization).where(Organization.id == org_id))).scalar_one_or_none()
    return [row] if row else []


@router.post("", response_model=OrganizationOut, status_code=201)
async def create_organization(
    payload: OrganizationCreate,
    ctx: AuthContext = Depends(require_permissions("*")),
    db: AsyncSession = Depends(get_db),
):
    if not ctx.is_super_admin:
        raise ForbiddenException("Only Platform Super Admin can create organizations")
    existing = (await db.execute(select(Organization).where(Organization.slug == payload.slug))).scalar_one_or_none()
    if existing:
        raise ConflictException("Organization slug already exists")
    org = Organization(**payload.model_dump())
    db.add(org)
    await db.flush()
    await record_audit(
        db,
        action="ORGANIZATION_CREATED",
        resource_type="organization",
        resource_id=str(org.id),
        actor_user_id=ctx.user.id,
        details={"slug": org.slug},
    )
    await db.commit()
    await db.refresh(org)
    return org


@router.get("/current", response_model=OrganizationOut)
async def get_current_organization(
    ctx: AuthContext = Depends(require_permissions("org:read")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    org = (await db.execute(select(Organization).where(Organization.id == org_id))).scalar_one_or_none()
    if not org:
        raise NotFoundException("Organization not found")
    return org


@router.patch("/current", response_model=OrganizationOut)
async def update_current_organization(
    payload: OrganizationUpdate,
    ctx: AuthContext = Depends(require_permissions("org:write")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    org = (await db.execute(select(Organization).where(Organization.id == org_id))).scalar_one_or_none()
    if not org:
        raise NotFoundException("Organization not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(org, k, v)
    await record_audit(
        db,
        action="ORGANIZATION_UPDATED",
        resource_type="organization",
        resource_id=str(org.id),
        organization_id=org.id,
        actor_user_id=ctx.user.id,
    )
    await db.commit()
    await db.refresh(org)
    return org


@router.get("/users", response_model=list[OrgUserOut])
async def list_org_users(
    ctx: AuthContext = Depends(require_permissions("users:read")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    rows = (
        await db.execute(
            select(User, OrganizationMembership)
            .join(OrganizationMembership, OrganizationMembership.user_id == User.id)
            .where(OrganizationMembership.organization_id == org_id)
        )
    ).all()
    return [
        OrgUserOut(
            id=u.id,
            email=u.email,
            full_name=u.full_name,
            phone=u.phone,
            role=m.role,
            assigned_location_ids=[str(x) for x in (m.assigned_location_ids or [])],
            is_active=m.is_active and u.is_active,
        )
        for u, m in rows
    ]


@router.post("/users", response_model=OrgUserOut, status_code=201)
async def create_org_user(
    payload: OrgUserCreate,
    ctx: AuthContext = Depends(require_permissions("users:write")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    if payload.role == UserRole.PLATFORM_SUPER_ADMIN.value and not ctx.is_super_admin:
        raise ForbiddenException("Cannot assign PLATFORM_SUPER_ADMIN role")
    if payload.role != UserRole.CUSTOMER.value:
        await enforce_subscription_quota(db, org_id, "staff")

    existing = (await db.execute(select(User).where(User.email == payload.email.lower()))).scalar_one_or_none()
    if existing:
        existing_mem = (
            await db.execute(
                select(OrganizationMembership).where(
                    OrganizationMembership.organization_id == org_id,
                    OrganizationMembership.user_id == existing.id,
                )
            )
        ).scalar_one_or_none()
        if existing_mem:
            raise ConflictException("User already belongs to this organization")
        user = existing
    else:
        user = User(
            email=payload.email.lower(),
            password_hash=hash_password(payload.password),
            full_name=payload.full_name,
            phone=payload.phone,
            is_active=True,
            is_super_admin=False,
        )
        db.add(user)
        await db.flush()

    mem = OrganizationMembership(
        organization_id=org_id,
        user_id=user.id,
        role=payload.role,
        assigned_location_ids=payload.assigned_location_ids,
        is_active=True,
    )
    db.add(mem)
    await record_audit(
        db,
        action="ORG_USER_ADDED",
        resource_type="user",
        resource_id=str(user.id),
        organization_id=org_id,
        actor_user_id=ctx.user.id,
        details={"role": payload.role},
    )
    await db.commit()

    return OrgUserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        phone=user.phone,
        role=mem.role,
        assigned_location_ids=[str(x) for x in (mem.assigned_location_ids or [])],
        is_active=mem.is_active,
    )


@router.get("/current/subscription", response_model=SubscriptionSummaryOut)
async def get_current_subscription_summary(
    ctx: AuthContext = Depends(require_permissions("org:read")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    org = (await db.execute(select(Organization).where(Organization.id == org_id))).scalar_one_or_none()
    if not org:
        raise NotFoundException("Organization not found")
    sub = await get_latest_subscription(db, org_id)
    plan_id = sub.plan_id if sub else org.plan_id
    plan = (
        (await db.execute(select(SubscriptionPlan).where(SubscriptionPlan.id == plan_id))).scalar_one_or_none()
        if plan_id
        else None
    )
    limits = await get_effective_limits(db, org_id)
    usage = await get_usage_counts(db, org_id)
    invoices = (
        await db.execute(
            select(SubscriptionInvoice)
            .where(SubscriptionInvoice.organization_id == org_id)
            .order_by(SubscriptionInvoice.created_at.desc())
        )
    ).scalars().all()
    return SubscriptionSummaryOut(
        organization=org,
        plan=plan,
        subscription=sub,
        limits=limits,
        usage=usage,
        invoices=list(invoices),
    )


@router.post("/current/subscription/activate", response_model=SubscriptionSummaryOut)
async def activate_current_subscription(
    payload: SubscriptionActivateRequest,
    ctx: AuthContext = Depends(require_permissions("org:write")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    sub, invoice = await activate_subscription(
        db, org_id, plan_id=payload.plan_id, gateway_ref=payload.gateway_ref
    )
    await record_audit(
        db,
        action="SUBSCRIPTION_ACTIVATED",
        resource_type="subscription",
        resource_id=str(sub.id),
        organization_id=org_id,
        actor_user_id=ctx.user.id,
        details={"invoice_number": invoice.invoice_number, "amount": str(invoice.amount)},
    )
    await db.commit()
    return await get_current_subscription_summary(ctx=ctx, db=db)


@router.post("/current/subscription/renew", response_model=SubscriptionSummaryOut)
async def renew_current_subscription(
    payload: SubscriptionRenewRequest,
    ctx: AuthContext = Depends(require_permissions("org:write")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    sub, invoice = await renew_subscription(
        db, org_id, months=payload.months, gateway_ref=payload.gateway_ref
    )
    await record_audit(
        db,
        action="SUBSCRIPTION_RENEWED",
        resource_type="subscription",
        resource_id=str(sub.id),
        organization_id=org_id,
        actor_user_id=ctx.user.id,
        details={"months": payload.months, "invoice_number": invoice.invoice_number},
    )
    await db.commit()
    return await get_current_subscription_summary(ctx=ctx, db=db)


@router.post("/current/subscription/change-plan", response_model=SubscriptionSummaryOut)
async def change_current_subscription_plan(
    payload: SubscriptionChangePlanRequest,
    ctx: AuthContext = Depends(require_permissions("org:write")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    # Only Platform Super Admin can attach custom enterprise overrides directly
    custom_limits = payload.custom_limits_json if ctx.is_super_admin else None
    sub, invoice = await change_subscription_plan(
        db,
        org_id,
        new_plan_id=payload.plan_id,
        custom_limits_json=custom_limits,
        gateway_ref=payload.gateway_ref,
    )
    await record_audit(
        db,
        action="SUBSCRIPTION_PLAN_CHANGED",
        resource_type="subscription",
        resource_id=str(sub.id),
        organization_id=org_id,
        actor_user_id=ctx.user.id,
        details={
            "new_plan_id": str(payload.plan_id),
            "invoice_number": invoice.invoice_number if invoice else None,
        },
    )
    await db.commit()
    return await get_current_subscription_summary(ctx=ctx, db=db)


@router.get("/current/invoices", response_model=list[SubscriptionInvoiceOut])
async def list_current_org_invoices(
    ctx: AuthContext = Depends(require_permissions("org:read")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    rows = (
        await db.execute(
            select(SubscriptionInvoice)
            .where(SubscriptionInvoice.organization_id == org_id)
            .order_by(SubscriptionInvoice.created_at.desc())
        )
    ).scalars().all()
    return list(rows)


@router.patch("/{org_id}/verification", response_model=OrganizationOut)
async def verify_business_organization(
    org_id: uuid.UUID,
    payload: BusinessVerificationUpdateRequest,
    ctx: AuthContext = Depends(require_permissions("org:write")),
    db: AsyncSession = Depends(get_db),
):
    if not ctx.is_super_admin:
        raise ForbiddenException("Only Platform Super Admin can update business verification status")
    org = await update_business_verification(
        db,
        org_id,
        verification_status=payload.verification_status,
        notes=payload.notes,
    )
    await record_audit(
        db,
        action="BUSINESS_VERIFICATION_UPDATED",
        resource_type="organization",
        resource_id=str(org.id),
        organization_id=org.id,
        actor_user_id=ctx.user.id,
        details={"verification_status": org.verification_status, "notes": payload.notes},
    )
    await db.commit()
    await db.refresh(org)
    return org


@router.post("/{org_id}/subscription/expire", response_model=SubscriptionOut)
async def admin_expire_org_subscription(
    org_id: uuid.UUID,
    ctx: AuthContext = Depends(require_permissions("org:write")),
    db: AsyncSession = Depends(get_db),
):
    if not ctx.is_super_admin:
        raise ForbiddenException("Only Platform Super Admin can expire tenant subscriptions")
    sub = await expire_subscription(db, org_id)
    await record_audit(
        db,
        action="SUBSCRIPTION_EXPIRED",
        resource_type="subscription",
        resource_id=str(sub.id),
        organization_id=org_id,
        actor_user_id=ctx.user.id,
    )
    await db.commit()
    await db.refresh(sub)
    return sub


@router.post("/{org_id}/subscription/change-plan", response_model=SubscriptionSummaryOut)
async def admin_change_org_subscription_plan(
    org_id: uuid.UUID,
    payload: SubscriptionChangePlanRequest,
    ctx: AuthContext = Depends(require_permissions("org:write")),
    db: AsyncSession = Depends(get_db),
):
    if not ctx.is_super_admin:
        raise ForbiddenException("Only Platform Super Admin can change another tenant's plan")
    sub, invoice = await change_subscription_plan(
        db,
        org_id,
        new_plan_id=payload.plan_id,
        custom_limits_json=payload.custom_limits_json,
        gateway_ref=payload.gateway_ref,
    )
    await record_audit(
        db,
        action="ADMIN_SUBSCRIPTION_PLAN_CHANGED",
        resource_type="subscription",
        resource_id=str(sub.id),
        organization_id=org_id,
        actor_user_id=ctx.user.id,
        details={"new_plan_id": str(payload.plan_id)},
    )
    await db.commit()
    org = (await db.execute(select(Organization).where(Organization.id == org_id))).scalar_one()
    plan = (await db.execute(select(SubscriptionPlan).where(SubscriptionPlan.id == sub.plan_id))).scalar_one_or_none()
    limits = await get_effective_limits(db, org_id)
    usage = await get_usage_counts(db, org_id)
    invoices = (
        await db.execute(
            select(SubscriptionInvoice)
            .where(SubscriptionInvoice.organization_id == org_id)
            .order_by(SubscriptionInvoice.created_at.desc())
        )
    ).scalars().all()
    return SubscriptionSummaryOut(
        organization=org,
        plan=plan,
        subscription=sub,
        limits=limits,
        usage=usage,
        invoices=list(invoices),
    )


@router.get("/platform/subscriptions", response_model=PlatformSubscriptionOverviewOut)
async def get_platform_subscription_overview(
    ctx: AuthContext = Depends(require_permissions("org:read")),
    db: AsyncSession = Depends(get_db),
):
    if not ctx.is_super_admin:
        raise ForbiddenException("Only Platform Super Admin can access platform subscription overview")

    orgs = (await db.execute(select(Organization).order_by(Organization.created_at.desc()))).scalars().all()
    plans_by_id = {
        p.id: p for p in (await db.execute(select(SubscriptionPlan))).scalars().all()
    }

    rows: list[PlatformTenantSubscriptionRow] = []
    verified_count = 0
    pending_count = 0
    active_subs = 0
    trial_subs = 0
    expired_subs = 0
    mrr = Decimal("0.00")

    for org in orgs:
        if org.verification_status == BusinessVerificationStatus.VERIFIED.value:
            verified_count += 1
        elif org.verification_status == BusinessVerificationStatus.PENDING.value:
            pending_count += 1

        sub = await get_latest_subscription(db, org.id)
        plan_id = sub.plan_id if sub else org.plan_id
        plan = plans_by_id.get(plan_id) if plan_id else None
        if sub:
            if sub.status == SubscriptionStatus.ACTIVE.value:
                active_subs += 1
                if plan:
                    mrr += plan.monthly_price
            elif sub.status == SubscriptionStatus.TRIAL.value:
                trial_subs += 1
            elif sub.status == SubscriptionStatus.EXPIRED.value:
                expired_subs += 1

        limits = await get_effective_limits(db, org.id)
        usage = await get_usage_counts(db, org.id)
        rows.append(
            PlatformTenantSubscriptionRow(
                organization=org,
                plan=plan,
                subscription=sub,
                usage=usage,
                limits=limits,
            )
        )

    return PlatformSubscriptionOverviewOut(
        total_organizations=len(orgs),
        verified_businesses=verified_count,
        pending_verifications=pending_count,
        active_subscriptions=active_subs,
        trial_subscriptions=trial_subs,
        expired_subscriptions=expired_subs,
        estimated_mrr=mrr,
        tenants=rows,
    )
