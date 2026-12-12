import uuid
from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, Field


class HoldReservationRequest(BaseModel):
    location_id: uuid.UUID
    slot_id: uuid.UUID
    vehicle_id: uuid.UUID | None = None
    start_time: datetime
    end_time: datetime
    idempotency_key: str | None = Field(default=None, max_length=100)
    notes: str | None = Field(default=None, max_length=500)


class WalkInCreateRequest(BaseModel):
    location_id: uuid.UUID
    slot_id: uuid.UUID
    license_plate: str = Field(min_length=2, max_length=32)
    vehicle_type: str = "STANDARD"
    estimated_hours: int = Field(default=2, ge=1, le=72)


class ReservationOut(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    location_id: uuid.UUID
    slot_id: uuid.UUID
    customer_id: uuid.UUID | None
    vehicle_id: uuid.UUID | None
    booking_reference: str
    booking_type: str
    status: str
    start_time: datetime
    end_time: datetime
    hold_expires_at: datetime | None
    actual_entry_at: datetime | None
    actual_exit_at: datetime | None
    estimated_amount: Decimal
    final_amount: Decimal
    overstay_amount: Decimal
    currency: str
    notes: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class QRTicketOut(BaseModel):
    id: uuid.UUID
    reservation_id: uuid.UUID
    token_prefix: str
    status: str
    valid_from: datetime
    valid_until: datetime
    entered_at: datetime | None
    exited_at: datetime | None
    qr_payload: str | None = None

    model_config = {"from_attributes": True}


class GateVerifyRequest(BaseModel):
    location_id: uuid.UUID
    qr_payload: str = Field(min_length=8, max_length=256)
    license_plate: str | None = None
    device_id: uuid.UUID | None = None
    confirm_overstay_payment: bool = False
    overstay_payment_method: str = "CASH"
    confirm_slot_clear: bool = True


class GateVerifyResponse(BaseModel):
    granted: bool
    action: str
    message: str
    reservation_id: uuid.UUID | None = None
    booking_reference: str | None = None
    slot_id: uuid.UUID | None = None
    slot_number: str | None = None
    vehicle_plate: str | None = None
    overstay_amount: Decimal = Decimal("0.00")
    payment_required: bool = False
    overstay_settled: bool = False


class ManualBarrierRequest(BaseModel):
    location_id: uuid.UUID
    reason: str = Field(min_length=3, max_length=255)
    license_plate: str | None = None
    device_id: uuid.UUID | None = None


class GateAccessLogOut(BaseModel):
    id: uuid.UUID
    location_id: uuid.UUID
    reservation_id: uuid.UUID | None
    operator_user_id: uuid.UUID | None = None
    action: str
    reason: str | None
    license_plate: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class GateSessionSummary(BaseModel):
    reservation_id: uuid.UUID
    booking_reference: str
    slot_id: uuid.UUID
    slot_number: str | None = None
    status: str
    start_time: datetime
    end_time: datetime
    actual_entry_at: datetime | None = None


class GateDashboardOut(BaseModel):
    recent_entries: list[GateAccessLogOut]
    recent_exits: list[GateAccessLogOut]
    invalid_scans: list[GateAccessLogOut]
    currently_parked: list[GateSessionSummary]
    active_reservations: list[GateSessionSummary]
