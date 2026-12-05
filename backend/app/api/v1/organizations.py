import uuid
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, require_permissions, require_tenant_id
from app.core.exceptions import ConflictException, ForbiddenException, NotFoundException
from app.core.security import hash_password
from app.db.session import get_db
from app.models.auth import OrganizationMembership, User
from app.models.enums import UserRole
from app.models.organization import Organization, SubscriptionPlan
from app.schemas.organization import (
    OrganizationCreate,
    OrganizationOut,
    OrganizationUpdate,
    OrgUserCreate,
    OrgUserOut,
    SubscriptionPlanOut,
)
from app.services.audit_service import record_audit

router = APIRouter(prefix="/organizations", tags=["Organizations & RBAC"])


@router.get("/plans", response_model=list[SubscriptionPlanOut])
async def list_subscription_plans(db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(SubscriptionPlan).where(SubscriptionPlan.is_active.is_(True)))).scalars().all()
    return list(rows)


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
