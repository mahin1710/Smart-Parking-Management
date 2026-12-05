import uuid
from datetime import datetime, timedelta, timezone
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import ConflictException, NotFoundException, UnauthorizedException
from app.core.security import (
    create_access_token,
    generate_secure_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.models.auth import OrganizationMembership, RefreshToken, User
from app.models.enums import UserRole
from app.models.organization import Organization
from app.schemas.auth import (
    LoginRequest,
    MembershipSummary,
    RegisterRequest,
    TokenResponse,
    UserSummary,
)
from app.services.audit_service import record_audit

settings = get_settings()


async def _build_token_response(
    db: AsyncSession,
    user: User,
    preferred_org_slug: str | None = None,
    family_id: uuid.UUID | None = None,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> TokenResponse:
    rows = (
        await db.execute(
            select(OrganizationMembership, Organization)
            .join(Organization, Organization.id == OrganizationMembership.organization_id)
            .where(OrganizationMembership.user_id == user.id, OrganizationMembership.is_active.is_(True))
        )
    ).all()

    memberships = [
        MembershipSummary(
            organization_id=org.id,
            organization_name=org.name,
            organization_slug=org.slug,
            role=m.role,
            assigned_location_ids=[str(x) for x in (m.assigned_location_ids or [])],
        )
        for m, org in rows
    ]

    active_org_id: uuid.UUID | None = None
    active_role: str | None = UserRole.PLATFORM_SUPER_ADMIN.value if user.is_super_admin else None

    if memberships:
        chosen = memberships[0]
        if preferred_org_slug:
            for m in memberships:
                if m.organization_slug == preferred_org_slug:
                    chosen = m
                    break
        active_org_id = chosen.organization_id
        if not user.is_super_admin:
            active_role = chosen.role

    access_token = create_access_token(
        user_id=user.id,
        organization_id=active_org_id,
        role=active_role,
        is_super_admin=user.is_super_admin,
    )

    raw_refresh = generate_secure_token(48)
    fam = family_id or uuid.uuid4()
    rt = RefreshToken(
        user_id=user.id,
        token_hash=hash_token(raw_refresh),
        family_id=fam,
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        user_agent=user_agent,
        ip_address=ip_address,
    )
    db.add(rt)

    return TokenResponse(
        access_token=access_token,
        refresh_token=raw_refresh,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserSummary(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            phone=user.phone,
            is_super_admin=user.is_super_admin,
            is_active=user.is_active,
        ),
        active_organization_id=active_org_id,
        active_role=active_role,
        memberships=memberships,
    )


async def login_user(
    db: AsyncSession,
    data: LoginRequest,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> TokenResponse:
    user = (await db.execute(select(User).where(User.email == data.email.lower()))).scalar_one_or_none()
    if not user or not verify_password(data.password, user.password_hash):
        await record_audit(
            db,
            action="LOGIN_FAILED",
            resource_type="user",
            details={"email": data.email.lower()},
            ip_address=ip_address,
            user_agent=user_agent,
        )
        await db.commit()
        raise UnauthorizedException("Invalid email or password")

    if not user.is_active:
        raise UnauthorizedException("User account is disabled")

    token_resp = await _build_token_response(
        db,
        user,
        preferred_org_slug=data.organization_slug,
        user_agent=user_agent,
        ip_address=ip_address,
    )
    await record_audit(
        db,
        action="LOGIN_SUCCESS",
        resource_type="user",
        resource_id=str(user.id),
        organization_id=token_resp.active_organization_id,
        actor_user_id=user.id,
        ip_address=ip_address,
        user_agent=user_agent,
    )
    await db.commit()
    return token_resp


async def register_customer(
    db: AsyncSession,
    data: RegisterRequest,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> TokenResponse:
    existing = (await db.execute(select(User).where(User.email == data.email.lower()))).scalar_one_or_none()
    if existing:
        raise ConflictException("Email is already registered")

    org = (await db.execute(select(Organization).where(Organization.slug == data.organization_slug))).scalar_one_or_none()
    if not org:
        raise NotFoundException(f"Organization '{data.organization_slug}' not found")

    user = User(
        email=data.email.lower(),
        password_hash=hash_password(data.password),
        full_name=data.full_name,
        phone=data.phone,
        is_active=True,
        is_super_admin=False,
    )
    db.add(user)
    await db.flush()

    db.add(
        OrganizationMembership(
            organization_id=org.id,
            user_id=user.id,
            role=UserRole.CUSTOMER.value,
            assigned_location_ids=[],
            is_active=True,
        )
    )
    await db.flush()

    token_resp = await _build_token_response(
        db, user, preferred_org_slug=org.slug, user_agent=user_agent, ip_address=ip_address
    )
    await record_audit(
        db,
        action="CUSTOMER_REGISTERED",
        resource_type="user",
        resource_id=str(user.id),
        organization_id=org.id,
        actor_user_id=user.id,
        ip_address=ip_address,
    )
    await db.commit()
    return token_resp


async def rotate_refresh_token(
    db: AsyncSession,
    raw_refresh_token: str,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> TokenResponse:
    token_h = hash_token(raw_refresh_token)
    rt = (await db.execute(select(RefreshToken).where(RefreshToken.token_hash == token_h))).scalar_one_or_none()

    if not rt:
        raise UnauthorizedException("Invalid refresh token")

    now = datetime.now(timezone.utc)
    if rt.revoked_at is not None:
        # Refresh token reuse detected -> revoke entire token family
        await db.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == rt.family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        await db.commit()
        raise UnauthorizedException("Refresh token reuse detected. Session family revoked.")

    expires_at = rt.expires_at if rt.expires_at.tzinfo else rt.expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        raise UnauthorizedException("Refresh token expired")

    user = (await db.execute(select(User).where(User.id == rt.user_id, User.is_active.is_(True)))).scalar_one_or_none()
    if not user:
        raise UnauthorizedException("User not found or inactive")

    rt.revoked_at = now
    token_resp = await _build_token_response(
        db, user, family_id=rt.family_id, user_agent=user_agent, ip_address=ip_address
    )
    await db.commit()
    return token_resp


async def revoke_refresh_token(db: AsyncSession, raw_refresh_token: str) -> None:
    token_h = hash_token(raw_refresh_token)
    rt = (await db.execute(select(RefreshToken).where(RefreshToken.token_hash == token_h))).scalar_one_or_none()
    if rt and rt.revoked_at is None:
        rt.revoked_at = datetime.now(timezone.utc)
        await db.commit()
