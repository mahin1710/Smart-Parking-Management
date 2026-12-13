import uuid
from decimal import Decimal
from pydantic import BaseModel, EmailStr, Field


class SubscriptionPlanOut(BaseModel):
    id: uuid.UUID
    name: str
    code: str
    monthly_price: Decimal
    max_locations: int
    max_slots: int
    max_devices: int
    features_json: dict
    is_active: bool

    model_config = {"from_attributes": True}


class OrganizationCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    slug: str = Field(min_length=2, max_length=100, pattern=r"^[a-z0-9-]+$")
    plan_id: uuid.UUID | None = None
    timezone: str = "Asia/Dhaka"
    currency: str = "BDT"
    hold_ttl_minutes: int = Field(default=10, ge=1, le=60)
    grace_period_minutes: int = Field(default=15, ge=0, le=120)
    no_show_minutes: int = Field(default=60, ge=5, le=480)


class OrganizationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    status: str | None = None
    timezone: str | None = None
    currency: str | None = None
    hold_ttl_minutes: int | None = Field(default=None, ge=1, le=60)
    grace_period_minutes: int | None = Field(default=None, ge=0, le=120)
    no_show_minutes: int | None = Field(default=None, ge=5, le=480)
    settings_json: dict | None = None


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

    model_config = {"from_attributes": True}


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
