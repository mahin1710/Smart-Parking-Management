import uuid
from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, Field


class LocationCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    code: str = Field(min_length=2, max_length=40)
    address: str = Field(min_length=3, max_length=255)
    city: str = Field(default="Dhaka", max_length=100)
    country: str = Field(default="Bangladesh", max_length=100)
    latitude: float = Field(default=23.8103, ge=-90, le=90)
    longitude: float = Field(default=90.4125, ge=-180, le=180)
    total_capacity: int = Field(default=50, ge=1)
    operating_hours_json: dict = Field(default_factory=dict)


class LocationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    address: str | None = Field(default=None, min_length=3, max_length=255)
    city: str | None = Field(default=None, max_length=100)
    country: str | None = Field(default=None, max_length=100)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    total_capacity: int | None = Field(default=None, ge=1)
    is_active: bool | None = None
    operating_hours_json: dict | None = None


class LocationOut(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    code: str
    address: str
    city: str
    country: str
    latitude: float
    longitude: float
    total_capacity: int
    is_active: bool
    operating_hours_json: dict

    model_config = {"from_attributes": True}


class FloorCreate(BaseModel):
    location_id: uuid.UUID
    name: str = Field(min_length=1, max_length=100)
    level_number: int = 0
    sort_order: int = 0


class FloorOut(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    location_id: uuid.UUID
    name: str
    level_number: int
    sort_order: int
    is_active: bool

    model_config = {"from_attributes": True}


class ZoneCreate(BaseModel):
    location_id: uuid.UUID
    floor_id: uuid.UUID
    name: str = Field(min_length=1, max_length=100)
    code: str = Field(min_length=1, max_length=30)
    zone_type: str = "GENERAL"


class ZoneOut(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    location_id: uuid.UUID
    floor_id: uuid.UUID
    name: str
    code: str
    zone_type: str
    is_active: bool

    model_config = {"from_attributes": True}


class SlotCreate(BaseModel):
    location_id: uuid.UUID
    floor_id: uuid.UUID
    zone_id: uuid.UUID
    slot_number: str = Field(min_length=1, max_length=40)
    slot_type: str = "STANDARD"
    base_hourly_rate: Decimal = Field(default=Decimal("50.00"), ge=0)
    pricing_policy_id: uuid.UUID | None = None
    sensor_device_id: uuid.UUID | None = None


class SlotUpdate(BaseModel):
    slot_number: str | None = Field(default=None, min_length=1, max_length=40)
    slot_type: str | None = None
    base_hourly_rate: Decimal | None = Field(default=None, ge=0)
    occupancy_status: str | None = None
    is_active: bool | None = None
    pricing_policy_id: uuid.UUID | None = None
    sensor_device_id: uuid.UUID | None = None


class SlotOut(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    location_id: uuid.UUID
    floor_id: uuid.UUID
    zone_id: uuid.UUID
    slot_number: str
    slot_type: str
    base_hourly_rate: Decimal
    occupancy_status: str
    is_active: bool
    pricing_policy_id: uuid.UUID | None = None
    sensor_device_id: uuid.UUID | None

    model_config = {"from_attributes": True}


class SlotDetailOut(SlotOut):
    reservation_status: str | None = None
    effective_status: str = "AVAILABLE"
    floor_name: str | None = None
    zone_name: str | None = None
    pricing_policy_name: str | None = None


class CategoryItem(BaseModel):
    code: str
    label: str


class ParkingCategoriesOut(BaseModel):
    slot_categories: list[CategoryItem]
    vehicle_categories: list[CategoryItem]


class SlotHistoryReservation(BaseModel):
    id: uuid.UUID
    booking_reference: str
    status: str
    booking_type: str
    start_time: datetime
    end_time: datetime
    actual_entry_at: datetime | None = None
    actual_exit_at: datetime | None = None

    model_config = {"from_attributes": True}


class SlotHistoryGateEvent(BaseModel):
    id: uuid.UUID
    action: str
    reason: str | None = None
    license_plate: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class SlotHistoryOut(BaseModel):
    slot_id: uuid.UUID
    slot_number: str
    reservations: list[SlotHistoryReservation]
    gate_events: list[SlotHistoryGateEvent]


class PricingPolicyCreate(BaseModel):
    location_id: uuid.UUID | None = None
    name: str = Field(min_length=2, max_length=120)
    slot_type: str = "STANDARD"
    base_hourly_rate: Decimal = Field(ge=0)
    peak_multiplier: Decimal = Field(default=Decimal("1.25"), ge=1)
    peak_start_hour: int = Field(default=9, ge=0, le=23)
    peak_end_hour: int = Field(default=18, ge=0, le=23)
    weekend_multiplier: Decimal = Field(default=Decimal("1.10"), ge=1)
    daily_max_cap: Decimal | None = Field(default=None, ge=0)
    overstay_hourly_rate: Decimal = Field(default=Decimal("80.00"), ge=0)
    grace_minutes: int = Field(default=15, ge=0, le=120)


class PricingPolicyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    slot_type: str | None = None
    base_hourly_rate: Decimal | None = Field(default=None, ge=0)
    peak_multiplier: Decimal | None = Field(default=None, ge=1)
    peak_start_hour: int | None = Field(default=None, ge=0, le=23)
    peak_end_hour: int | None = Field(default=None, ge=0, le=23)
    weekend_multiplier: Decimal | None = Field(default=None, ge=1)
    daily_max_cap: Decimal | None = Field(default=None, ge=0)
    overstay_hourly_rate: Decimal | None = Field(default=None, ge=0)
    grace_minutes: int | None = Field(default=None, ge=0, le=120)
    is_active: bool | None = None


class PricingPolicyOut(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    location_id: uuid.UUID | None
    name: str
    slot_type: str
    base_hourly_rate: Decimal
    peak_multiplier: Decimal
    peak_start_hour: int
    peak_end_hour: int
    weekend_multiplier: Decimal
    daily_max_cap: Decimal | None
    overstay_hourly_rate: Decimal
    grace_minutes: int
    is_active: bool

    model_config = {"from_attributes": True}


class PriceQuoteRequest(BaseModel):
    location_id: uuid.UUID
    slot_id: uuid.UUID
    start_time: datetime
    end_time: datetime


class PriceLineItem(BaseModel):
    label: str
    amount: Decimal


class PriceQuoteResponse(BaseModel):
    slot_id: uuid.UUID
    duration_hours: Decimal
    base_rate: Decimal
    base_charge: Decimal = Decimal("0.00")
    peak_surcharge: Decimal = Decimal("0.00")
    weekend_surcharge: Decimal = Decimal("0.00")
    ev_charging_fee: Decimal = Decimal("0.00")
    service_fee: Decimal = Decimal("0.00")
    tax_amount: Decimal = Decimal("0.00")
    estimated_amount: Decimal
    currency: str = "BDT"
    applied_policy_name: str | None = None
    line_items: list[PriceLineItem] = []


class VehicleCreate(BaseModel):
    license_plate: str = Field(min_length=2, max_length=32)
    vehicle_type: str = "STANDARD"
    make_model: str | None = None
    color: str | None = None


class VehicleOut(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    user_id: uuid.UUID | None
    license_plate: str
    vehicle_type: str
    make_model: str | None
    color: str | None

    model_config = {"from_attributes": True}
