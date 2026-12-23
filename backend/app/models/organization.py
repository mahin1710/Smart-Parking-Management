import uuid
from datetime import datetime
from decimal import Decimal
from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, Numeric, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base, TimestampMixin
from app.models.enums import (
    BusinessVerificationStatus,
    InvoiceStatus,
    OrganizationStatus,
    SubscriptionStatus,
)


class SubscriptionPlan(Base, TimestampMixin):
    __tablename__ = "subscription_plans"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    monthly_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("0.00"))
    max_locations: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    max_slots: Mapped[int] = mapped_column(Integer, nullable=False, default=150)
    max_staff: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    max_devices: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    trial_days: Mapped[int] = mapped_column(Integer, nullable=False, default=14)
    features_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    organizations: Mapped[list["Organization"]] = relationship("Organization", back_populates="plan")
    subscriptions: Mapped[list["Subscription"]] = relationship("Subscription", back_populates="plan")


class Organization(Base, TimestampMixin):
    __tablename__ = "organizations"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    plan_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("subscription_plans.id"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(30), nullable=False, default=OrganizationStatus.ACTIVE.value)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="Asia/Dhaka")
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="BDT")
    hold_ttl_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    grace_period_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    no_show_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    settings_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    # Business profile & verification
    legal_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    registration_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    tax_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    contact_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    contact_phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    address: Mapped[str | None] = mapped_column(String(300), nullable=True)
    city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    country: Mapped[str] = mapped_column(String(100), nullable=False, default="Bangladesh")
    verification_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default=BusinessVerificationStatus.PENDING.value
    )
    verification_notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    plan: Mapped["SubscriptionPlan | None"] = relationship("SubscriptionPlan", back_populates="organizations")
    subscriptions: Mapped[list["Subscription"]] = relationship(
        "Subscription", back_populates="organization", cascade="all, delete-orphan"
    )
    invoices: Mapped[list["SubscriptionInvoice"]] = relationship(
        "SubscriptionInvoice", back_populates="organization", cascade="all, delete-orphan"
    )
    memberships: Mapped[list["OrganizationMembership"]] = relationship(  # type: ignore[name-defined]
        "OrganizationMembership", back_populates="organization", cascade="all, delete-orphan"
    )


class Subscription(Base, TimestampMixin):
    __tablename__ = "subscriptions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("subscription_plans.id"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(30), nullable=False, default=SubscriptionStatus.TRIAL.value, index=True)
    trial_ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    current_period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    current_period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    auto_renew: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    custom_limits_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    organization: Mapped["Organization"] = relationship("Organization", back_populates="subscriptions")
    plan: Mapped["SubscriptionPlan"] = relationship("SubscriptionPlan", back_populates="subscriptions")
    invoices: Mapped[list["SubscriptionInvoice"]] = relationship(
        "SubscriptionInvoice", back_populates="subscription", cascade="all, delete-orphan"
    )


class SubscriptionInvoice(Base, TimestampMixin):
    __tablename__ = "subscription_invoices"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    subscription_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("subscriptions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("subscription_plans.id"), nullable=False
    )
    invoice_number: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("0.00"))
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="BDT")
    status: Mapped[str] = mapped_column(String(30), nullable=False, default=InvoiceStatus.ISSUED.value, index=True)
    billing_period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    billing_period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    gateway_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)

    organization: Mapped["Organization"] = relationship("Organization", back_populates="invoices")
    subscription: Mapped["Subscription"] = relationship("Subscription", back_populates="invoices")
    plan: Mapped["SubscriptionPlan"] = relationship("SubscriptionPlan")
