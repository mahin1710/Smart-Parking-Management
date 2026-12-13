import uuid
from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, Field


class PaymentInitiateRequest(BaseModel):
    reservation_id: uuid.UUID
    idempotency_key: str = Field(min_length=8, max_length=128)
    gateway: str = "SSLCOMMERZ"


class PaymentInitiateResponse(BaseModel):
    payment_id: uuid.UUID
    transaction_id: str
    gateway: str
    amount: Decimal
    currency: str
    status: str
    gateway_url: str | None = None
    is_mock_mode: bool = False


class SSLCommerzVerifyRequest(BaseModel):
    transaction_id: str
    val_id: str
    status: str = "VALID"


class PaymentOut(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    reservation_id: uuid.UUID
    idempotency_key: str
    gateway: str
    transaction_id: str
    gateway_val_id: str | None
    amount: Decimal
    currency: str
    status: str
    verified_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class RefundRequestCreate(BaseModel):
    payment_id: uuid.UUID
    amount: Decimal = Field(gt=0)
    reason: str = Field(min_length=3, max_length=500)


class RefundDecisionRequest(BaseModel):
    approve: bool
    gateway_refund_ref: str | None = None


class RefundOut(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    payment_id: uuid.UUID
    reservation_id: uuid.UUID
    amount: Decimal
    reason: str
    status: str
    gateway_refund_ref: str | None
    processed_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class PaymentCallbackRequest(BaseModel):
    transaction_id: str
    status: str = Field(pattern="^(success|fail|cancel)$")
    val_id: str | None = None


class PaymentReceiptOut(BaseModel):
    receipt_number: str
    payment_id: uuid.UUID
    transaction_id: str
    booking_reference: str
    organization_name: str
    customer_name: str | None = None
    customer_email: str | None = None
    gateway: str
    amount: Decimal
    currency: str
    status: str
    verified_at: datetime | None
    created_at: datetime


class ReconciliationOut(BaseModel):
    checked_count: int
    reconciled_succeeded: int
    marked_failed: int
    details: list[dict]


class LocationRevenueItem(BaseModel):
    location_id: uuid.UUID
    location_name: str
    revenue: Decimal
    transaction_count: int


class GatewayBreakdownItem(BaseModel):
    gateway: str
    count: int
    amount: Decimal


class FinanceDashboardOut(BaseModel):
    currency: str
    daily_revenue: Decimal
    monthly_revenue: Decimal
    total_transactions: int
    successful_payments: int
    failed_payments: int
    pending_refunds: int
    location_wise_revenue: list[LocationRevenueItem]
    payment_method_breakdown: list[GatewayBreakdownItem]
