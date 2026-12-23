import uuid
from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, EmailStr, Field

from app.models.enums import BusinessVerificationStatus


class SubscriptionPlanOut(BaseModel):
    id: uuid.UUID
    name: str
    code: str
    monthly_price: Decimal
    max_locations: int
    max_slots: int
    max_staff: int
    max_devices: int
    trial_days: int
    features_json: dict
    is_active: bool

    model_config = {"from_attributes": True}


class SubscriptionPlanCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    code: str = Field(min_length=2, max_length=50, pattern=r"^[A-Z0-9_-]+$")
    monthly_price: Decimal = Field(ge=Decimal("0.00"))
    max_locations: int = Field(ge=1)
    max_slots: int = Field(ge=1)
    max_staff: int = Field(ge=1)
    max_devices: int = Field(ge=1)
    trial_days: int = Field(default=14, ge=0, le=90)
    features_json: dict = Field(default_factory=dict)
    is_active: bool = True


class SubscriptionPlanUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    monthly_price: Decimal | None = Field(default=None, ge=Decimal("0.00"))
    max_locations: int | None = Field(default=None, ge=1)
    max_slots: int | None = Field(default=None, ge=1)
    max_staff: int | None = Field(default=None, ge=1)
    max_devices: int | None = Field(default=None, ge=1)
    trial_days: int | None = Field(default=None, ge=0, le=90)
    features_json: dict | None = None
    is_active: bool | None = None


class OrganizationCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    slug: str = Field(min_length=2, max_length=100, pattern=r"^[a-z0-9-]+$")
    plan_id: uuid.UUID | None = None
    timezone: str = "Asia/Dhaka"
    currency: str = "BDT"
    hold_ttl_minutes: int = Field(default=10, ge=1, le=60)
    grace_period_minutes: int = Field(default=15, ge=0, le=120)
    no_show_minutes: int = Field(default=60, ge=5, le=480)
    legal_name: str | None = None
    registration_number: str | None = None
    tax_id: str | None = None
    contact_email: EmailStr | None = None
    contact_phone: str | None = None
    address: str | None = None
    city: str | None = None
    country: str = "Bangladesh"


class OrganizationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    status: str | None = None
    timezone: str | None = None
    currency: str | None = None
    hold_ttl_minutes: int | None = Field(default=None, ge=1, le=60)
    grace_period_minutes: int | None = Field(default=None, ge=0, le=120)
    no_show_minutes: int | None = Field(default=None, ge=5, le=480)
    settings_json: dict | None = None
    legal_name: str | None = None
    registration_number: str | None = None
    tax_id: str | None = None
    contact_email: EmailStr | None = None
    contact_phone: str | None = None
    address: str | None = None
    city: str | None = None
    country: str | None = None


class OrganizationOut(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    plan_id: uuid.UUID | None
    status: str
    timezone: str
    currency: str
    hold_ttl_minutes: int
    grace_period_minutes: int
    no_show_minutes: int
    settings_json: dict = {}
    legal_name: str | None = None
    registration_number: str | None = None
    tax_id: str | None = None
    contact_email: str | None = None
    contact_phone: str | None = None
    address: str | None = None
    city: str | None = None
    country: str = "Bangladesh"
    verification_status: str = BusinessVerificationStatus.PENDING.value
    verification_notes: str | None = None
    verified_at: datetime | None = None

    model_config = {"from_attributes": True}


class BusinessOnboardingRequest(BaseModel):
    business_name: str = Field(min_length=2, max_length=150)
    slug: str = Field(min_length=2, max_length=100, pattern=r"^[a-z0-9-]+$")
    owner_full_name: str = Field(min_length=2, max_length=150)
    owner_email: EmailStr
    owner_password: str = Field(min_length=8, max_length=128)
    plan_code: str = "STARTER"
    legal_name: str | None = None
    registration_number: str | None = None
    tax_id: str | None = None
    contact_email: EmailStr | None = None
    contact_phone: str | None = None
    address: str | None = None
    city: str | None = None
    country: str = "Bangladesh"
    timezone: str = "Asia/Dhaka"
    currency: str = "BDT"
    start_trial: bool = True


class SubscriptionOut(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    plan_id: uuid.UUID
    status: str
    trial_ends_at: datetime | None
    current_period_start: datetime
    current_period_end: datetime
    auto_renew: bool
    cancelled_at: datetime | None
    custom_limits_json: dict = {}

    model_config = {"from_attributes": True}


class SubscriptionInvoiceOut(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    subscription_id: uuid.UUID
    plan_id: uuid.UUID
    invoice_number: str
    amount: Decimal
    currency: str
    status: str
    billing_period_start: datetime
    billing_period_end: datetime
    due_at: datetime
    paid_at: datetime | None
    gateway_ref: str | None
    notes: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class BusinessOnboardingResponse(BaseModel):
    organization: OrganizationOut
    subscription: SubscriptionOut
    invoice: SubscriptionInvoiceOut
    owner_email: EmailStr


class SubscriptionActivateRequest(BaseModel):
    plan_id: uuid.UUID | None = None
    gateway_ref: str | None = None


class SubscriptionRenewRequest(BaseModel):
    months: int = Field(default=1, ge=1, le=24)
    gateway_ref: str | None = None


class SubscriptionChangePlanRequest(BaseModel):
    plan_id: uuid.UUID
    custom_limits_json: dict | None = None
    gateway_ref: str | None = None


class BusinessVerificationUpdateRequest(BaseModel):
    verification_status: BusinessVerificationStatus
    notes: str | None = Field(default=None, max_length=500)


class SubscriptionSummaryOut(BaseModel):
    organization: OrganizationOut
    plan: SubscriptionPlanOut | None
    subscription: SubscriptionOut | None
    limits: dict[str, int]
    usage: dict[str, int]
    invoices: list[SubscriptionInvoiceOut]


class PlatformTenantSubscriptionRow(BaseModel):
    organization: OrganizationOut
    plan: SubscriptionPlanOut | None
    subscription: SubscriptionOut | None
    usage: dict[str, int]
    limits: dict[str, int]


class PlatformSubscriptionOverviewOut(BaseModel):
    total_organizations: int
    verified_businesses: int
    pending_verifications: int
    active_subscriptions: int
    trial_subscriptions: int
    expired_subscriptions: int
    estimated_mrr: Decimal
    tenants: list[PlatformTenantSubscriptionRow]


class OrgUserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=150)
    phone: str | None = None
    role: str
    assigned_location_ids: list[str] = Field(default_factory=list)


class OrgUserOut(BaseModel):
    id: uuid.UUID
    email: EmailStr
    full_name: str
    phone: str | None
    role: str
    assigned_location_ids: list[str]
    is_active: bool
