import uuid
from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, get_auth_context
from app.core.rate_limit import check_rate_limit
from app.core.rbac import ROLE_PERMISSIONS
from app.db.session import get_db
from app.schemas.auth import (
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    LoginRequest,
    LogoutRequest,
    MeResponse,
    RefreshRequest,
    RegisterRequest,
    ResetPasswordRequest,
    SessionInfo,
    TokenResponse,
    VerificationTokenResponse,
    VerifyEmailRequest,
)
from app.schemas.common import MessageResponse
from app.services.auth_service import (
    create_email_verification,
    list_active_sessions,
    login_user,
    register_customer,
    request_password_reset,
    reset_password,
    revoke_all_sessions,
    revoke_refresh_token,
    revoke_session_family,
    rotate_refresh_token,
    verify_email_token,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    await check_rate_limit(request, key_prefix="auth_login", max_requests=30, window_seconds=60)
    return await login_user(
        db,
        payload,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )


@router.post("/register", response_model=TokenResponse, status_code=201)
async def register(
    payload: RegisterRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    await check_rate_limit(request, key_prefix="auth_register", max_requests=20, window_seconds=60)
    return await register_customer(
        db,
        payload,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    payload: RefreshRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    return await rotate_refresh_token(
        db,
        payload.refresh_token,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )


@router.post("/logout", response_model=MessageResponse)
async def logout(
    payload: LogoutRequest,
    db: AsyncSession = Depends(get_db),
):
    await revoke_refresh_token(db, payload.refresh_token)
    return MessageResponse(message="Logged out successfully")


@router.get("/me", response_model=MeResponse)
async def get_me(ctx: AuthContext = Depends(get_auth_context)):
    perms = sorted(ROLE_PERMISSIONS.get(ctx.role or "", set()))
    return MeResponse(
        id=ctx.user.id,
        email=ctx.user.email,
        full_name=ctx.user.full_name,
        phone=ctx.user.phone,
        is_super_admin=ctx.user.is_super_admin,
        is_active=ctx.user.is_active,
        is_email_verified=ctx.user.is_email_verified,
        active_organization_id=ctx.organization_id,
        active_role=ctx.role,
        assigned_location_ids=ctx.assigned_location_ids,
        permissions=perms,
    )


@router.post("/forgot-password", response_model=ForgotPasswordResponse)
async def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    await check_rate_limit(request, key_prefix="auth_forgot_pw", max_requests=10, window_seconds=60)
    return await request_password_reset(
        db,
        payload.email,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )


@router.post("/reset-password", response_model=MessageResponse)
async def reset_password_endpoint(
    payload: ResetPasswordRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    await check_rate_limit(request, key_prefix="auth_reset_pw", max_requests=10, window_seconds=60)
    await reset_password(
        db,
        payload.token,
        payload.new_password,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )
    return MessageResponse(message="Password has been reset successfully. Please sign in again.")


@router.post("/resend-verification", response_model=VerificationTokenResponse)
async def resend_verification(
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await check_rate_limit(request, key_prefix="auth_verify_resend", max_requests=5, window_seconds=60)
    return await create_email_verification(db, ctx.user)


@router.post("/verify-email", response_model=MessageResponse)
async def verify_email(
    payload: VerifyEmailRequest,
    db: AsyncSession = Depends(get_db),
):
    await verify_email_token(db, payload.token)
    return MessageResponse(message="Email verified successfully.")


@router.get("/sessions", response_model=list[SessionInfo])
async def get_sessions(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await list_active_sessions(db, ctx.user.id)


@router.delete("/sessions/{family_id}", response_model=MessageResponse)
async def revoke_session(
    family_id: uuid.UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await revoke_session_family(db, ctx.user.id, family_id)
    return MessageResponse(message="Session revoked successfully.")


@router.post("/logout-all", response_model=MessageResponse)
async def logout_all(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await revoke_all_sessions(db, ctx.user.id)
    return MessageResponse(message="All active sessions have been revoked.")
