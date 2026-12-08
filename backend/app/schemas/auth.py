import uuid
from datetime import datetime
from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)
    organization_slug: str | None = None


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=150)
    phone: str | None = Field(default=None, max_length=32)
    organization_slug: str = Field(default="dhaka-metro", max_length=100)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=16)


class LogoutRequest(BaseModel):
    refresh_token: str = Field(min_length=16)


class MembershipSummary(BaseModel):
    organization_id: uuid.UUID
    organization_name: str
    organization_slug: str
    role: str
    assigned_location_ids: list[str]


class UserSummary(BaseModel):
    id: uuid.UUID
    email: EmailStr
    full_name: str
    phone: str | None
    is_super_admin: bool
    is_active: bool
    is_email_verified: bool = False


class MeResponse(UserSummary):
    active_organization_id: uuid.UUID | None = None
    active_role: str | None = None
    assigned_location_ids: list[str] = []
    permissions: list[str] = []


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserSummary
    active_organization_id: uuid.UUID | None
    active_role: str | None
    memberships: list[MembershipSummary]


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ForgotPasswordResponse(BaseModel):
    message: str
    dev_reset_token: str | None = None


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=16, max_length=256)
    new_password: str = Field(min_length=8, max_length=128)


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=16, max_length=256)


class VerificationTokenResponse(BaseModel):
    message: str
    dev_verification_token: str | None = None


class SessionInfo(BaseModel):
    family_id: uuid.UUID
    user_agent: str | None
    ip_address: str | None
    created_at: datetime
    expires_at: datetime
