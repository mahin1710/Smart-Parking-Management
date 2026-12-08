import uuid
from dataclasses import dataclass
from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ForbiddenException, UnauthorizedException
from app.core.rbac import has_permission
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.auth import OrganizationMembership, User
from app.models.enums import UserRole

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class AuthContext:
    user: User
    organization_id: uuid.UUID | None
    role: str | None
    assigned_location_ids: list[str]
    is_super_admin: bool


async def get_auth_context(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
    db: AsyncSession = Depends(get_db),
) -> AuthContext:
    if not credentials or not credentials.credentials:
        raise UnauthorizedException("Missing bearer token")

    try:
        payload = decode_access_token(credentials.credentials)
    except Exception:
        raise UnauthorizedException("Invalid or expired access token")

    if payload.get("type") != "access":
        raise UnauthorizedException("Invalid token type")

    user_id = uuid.UUID(payload["sub"])
    user = (await db.execute(select(User).where(User.id == user_id, User.is_active.is_(True)))).scalar_one_or_none()
    if not user:
        raise UnauthorizedException("User not found or inactive")

    org_id_str = x_organization_id or payload.get("org_id")
    if user.is_super_admin:
        parsed_org_id = uuid.UUID(org_id_str) if org_id_str else None
        return AuthContext(
            user=user,
            organization_id=parsed_org_id,
            role=UserRole.PLATFORM_SUPER_ADMIN.value,
            assigned_location_ids=[],
            is_super_admin=True,
        )

    if not org_id_str:
        raise ForbiddenException("No active organization context")

    org_id = uuid.UUID(org_id_str)
    membership = (
        await db.execute(
            select(OrganizationMembership).where(
                OrganizationMembership.user_id == user.id,
                OrganizationMembership.organization_id == org_id,
                OrganizationMembership.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()

    if not membership:
        raise ForbiddenException("User does not belong to the requested organization")

    return AuthContext(
        user=user,
        organization_id=org_id,
        role=membership.role,
        assigned_location_ids=[str(lid) for lid in (membership.assigned_location_ids or [])],
        is_super_admin=False,
    )


def require_permissions(*permissions: str):
    async def _checker(ctx: AuthContext = Depends(get_auth_context)) -> AuthContext:
        for perm in permissions:
            if not has_permission(ctx.role, perm, ctx.is_super_admin):
                raise ForbiddenException(f"Missing required permission: {perm}")
        return ctx

    return _checker


def require_any_permission(*permissions: str):
    async def _checker(ctx: AuthContext = Depends(get_auth_context)) -> AuthContext:
        if any(has_permission(ctx.role, perm, ctx.is_super_admin) for perm in permissions):
            return ctx
        raise ForbiddenException(f"Missing required permission (any of): {', '.join(permissions)}")

    return _checker


def require_tenant_id(ctx: AuthContext) -> uuid.UUID:
    if not ctx.organization_id:
        raise ForbiddenException("Organization context is required for this operation")
    return ctx.organization_id


def enforce_location_scope(ctx: AuthContext, location_id: uuid.UUID) -> None:
    if ctx.is_super_admin:
        return
    if ctx.assigned_location_ids and str(location_id) not in ctx.assigned_location_ids:
        raise ForbiddenException("Access denied for this parking location")
