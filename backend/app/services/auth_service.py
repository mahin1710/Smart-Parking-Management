import uuid
from datetime import datetime, timedelta, timezone
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import BadRequestException, ConflictException, NotFoundException, UnauthorizedException
from app.core.security import (
    create_access_token,
    generate_secure_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.models.auth import AuthActionToken, OrganizationMembership, RefreshToken, User
from app.models.enums import UserRole
from app.models.organization import Organization
from app.schemas.auth import (
    ForgotPasswordResponse,
    LoginRequest,
    MembershipSummary,
    RegisterRequest,
    SessionInfo,
    TokenResponse,
    UserSummary,
    VerificationTokenResponse,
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
            is_email_verified=user.is_email_verified,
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


async def request_password_reset(
    db: AsyncSession,
    email: str,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> ForgotPasswordResponse:
    """Create a single-use password reset token without leaking account existence."""
    user = (await db.execute(select(User).where(User.email == email.lower(), User.is_active.is_(True)))).scalar_one_or_none()
    dev_token: str | None = None

    if user:
        now = datetime.now(timezone.utc)
        await db.execute(
            update(AuthActionToken)
            .where(
                AuthActionToken.user_id == user.id,
                AuthActionToken.purpose == "PASSWORD_RESET",
                AuthActionToken.used_at.is_(None),
            )
            .values(used_at=now)
        )
        raw_token = generate_secure_token(32)
        db.add(
            AuthActionToken(
                user_id=user.id,
                token_hash=hash_token(raw_token),
                purpose="PASSWORD_RESET",
                expires_at=now + timedelta(minutes=30),
            )
        )
        await record_audit(
            db,
            action="PASSWORD_RESET_REQUESTED",
            resource_type="user",
            resource_id=str(user.id),
            actor_user_id=user.id,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        await db.commit()
        if settings.APP_ENV != "production":
            dev_token = raw_token

    return ForgotPasswordResponse(
        message="If an account with that email exists, a password reset link has been sent.",
        dev_reset_token=dev_token,
    )


async def reset_password(
    db: AsyncSession,
    raw_token: str,
    new_password: str,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> None:
    """Validate reset token, update Argon2id password, and revoke all active sessions."""
    now = datetime.now(timezone.utc)
    token_h = hash_token(raw_token)
    action_token = (
        await db.execute(
            select(AuthActionToken).where(
                AuthActionToken.token_hash == token_h,
                AuthActionToken.purpose == "PASSWORD_RESET",
            )
        )
    ).scalar_one_or_none()

    if not action_token or action_token.used_at is not None:
        raise BadRequestException("Invalid or already used password reset token", code="INVALID_RESET_TOKEN")

    expires_at = action_token.expires_at if action_token.expires_at.tzinfo else action_token.expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        raise BadRequestException("Password reset token has expired", code="EXPIRED_RESET_TOKEN")

    user = (await db.execute(select(User).where(User.id == action_token.user_id, User.is_active.is_(True)))).scalar_one_or_none()
    if not user:
        raise UnauthorizedException("User not found or inactive")

    user.password_hash = hash_password(new_password)
    action_token.used_at = now

    # Revoke all active refresh tokens on password reset
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    await record_audit(
        db,
        action="PASSWORD_RESET_COMPLETED",
        resource_type="user",
        resource_id=str(user.id),
        actor_user_id=user.id,
        ip_address=ip_address,
        user_agent=user_agent,
    )
    await db.commit()


async def create_email_verification(db: AsyncSession, user: User) -> VerificationTokenResponse:
    """Issue a single-use email verification token."""
    now = datetime.now(timezone.utc)
    await db.execute(
        update(AuthActionToken)
        .where(
            AuthActionToken.user_id == user.id,
            AuthActionToken.purpose == "EMAIL_VERIFY",
            AuthActionToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    raw_token = generate_secure_token(32)
    db.add(
        AuthActionToken(
            user_id=user.id,
            token_hash=hash_token(raw_token),
            purpose="EMAIL_VERIFY",
            expires_at=now + timedelta(hours=24),
        )
    )
    await db.commit()
    return VerificationTokenResponse(
        message="Verification email dispatched.",
        dev_verification_token=raw_token if settings.APP_ENV != "production" else None,
    )


async def verify_email_token(db: AsyncSession, raw_token: str) -> None:
    """Verify email ownership using a single-use token."""
    now = datetime.now(timezone.utc)
    token_h = hash_token(raw_token)
    action_token = (
        await db.execute(
            select(AuthActionToken).where(
                AuthActionToken.token_hash == token_h,
                AuthActionToken.purpose == "EMAIL_VERIFY",
            )
        )
    ).scalar_one_or_none()

    if not action_token or action_token.used_at is not None:
        raise BadRequestException("Invalid or already used verification token", code="INVALID_VERIFICATION_TOKEN")

    expires_at = action_token.expires_at if action_token.expires_at.tzinfo else action_token.expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        raise BadRequestException("Verification token has expired", code="EXPIRED_VERIFICATION_TOKEN")

    user = (await db.execute(select(User).where(User.id == action_token.user_id))).scalar_one_or_none()
    if not user:
        raise NotFoundException("User not found")

    user.is_email_verified = True
    action_token.used_at = now
    await record_audit(
        db,
        action="EMAIL_VERIFIED",
        resource_type="user",
        resource_id=str(user.id),
        actor_user_id=user.id,
    )
    await db.commit()


async def list_active_sessions(db: AsyncSession, user_id: uuid.UUID) -> list[SessionInfo]:
    """List active non-revoked refresh token sessions for a user."""
    now = datetime.now(timezone.utc)
    rows = (
        await db.execute(
            select(RefreshToken)
            .where(
                RefreshToken.user_id == user_id,
                RefreshToken.revoked_at.is_(None),
                RefreshToken.expires_at > now,
            )
            .order_by(RefreshToken.created_at.desc())
        )
    ).scalars().all()
    return [
        SessionInfo(
            family_id=r.family_id,
            user_agent=r.user_agent,
            ip_address=r.ip_address,
            created_at=r.created_at,
            expires_at=r.expires_at,
        )
        for r in rows
    ]


async def revoke_session_family(db: AsyncSession, user_id: uuid.UUID, family_id: uuid.UUID) -> None:
    """Revoke a specific session family belonging to the user."""
    now = datetime.now(timezone.utc)
    result = await db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.user_id == user_id,
            RefreshToken.family_id == family_id,
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    if result.rowcount == 0:
        raise NotFoundException("Active session not found")
    await db.commit()


async def revoke_all_sessions(db: AsyncSession, user_id: uuid.UUID) -> None:
    """Revoke all active sessions for the user."""
    now = datetime.now(timezone.utc)
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    await db.commit()
