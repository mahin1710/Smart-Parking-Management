import uuid
from decimal import Decimal
from sqlalchemy import JSON, Boolean, ForeignKey, Integer, Numeric, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base, TimestampMixin
from app.models.enums import OrganizationStatus


class SubscriptionPlan(Base, TimestampMixin):
    __tablename__ = "subscription_plans"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    monthly_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("0.00"))
    max_locations: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    max_slots: Mapped[int] = mapped_column(Integer, nullable=False, default=150)
    max_devices: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    features_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    organizations: Mapped[list["Organization"]] = relationship("Organization", back_populates="plan")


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

    plan: Mapped["SubscriptionPlan | None"] = relationship("SubscriptionPlan", back_populates="organizations")
    memberships: Mapped[list["OrganizationMembership"]] = relationship(
        "OrganizationMembership", back_populates="organization", cascade="all, delete-orphan"
    )
