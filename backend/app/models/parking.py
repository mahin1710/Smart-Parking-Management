import uuid
from decimal import Decimal
from sqlalchemy import JSON, Boolean, Float, ForeignKey, Integer, Numeric, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base, TenantMixin, TimestampMixin
from app.models.enums import OccupancyStatus, SlotType


class ParkingLocation(Base, TimestampMixin, TenantMixin):
    __tablename__ = "parking_locations"
    __table_args__ = (UniqueConstraint("organization_id", "code", name="uq_org_location_code"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    address: Mapped[str] = mapped_column(String(255), nullable=False)
    city: Mapped[str] = mapped_column(String(100), nullable=False, default="Dhaka")
    country: Mapped[str] = mapped_column(String(100), nullable=False, default="Bangladesh")
    latitude: Mapped[float] = mapped_column(Float, nullable=False, default=23.8103)
    longitude: Mapped[float] = mapped_column(Float, nullable=False, default=90.4125)
    total_capacity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    operating_hours_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    floors: Mapped[list["ParkingFloor"]] = relationship(
        "ParkingFloor", back_populates="location", cascade="all, delete-orphan"
    )
    slots: Mapped[list["ParkingSlot"]] = relationship(
        "ParkingSlot", back_populates="location", cascade="all, delete-orphan"
    )


class ParkingFloor(Base, TimestampMixin, TenantMixin):
    __tablename__ = "parking_floors"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    location_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("parking_locations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    level_number: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    location: Mapped["ParkingLocation"] = relationship("ParkingLocation", back_populates="floors")
    zones: Mapped[list["ParkingZone"]] = relationship(
        "ParkingZone", back_populates="floor", cascade="all, delete-orphan"
    )


class ParkingZone(Base, TimestampMixin, TenantMixin):
    __tablename__ = "parking_zones"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    location_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("parking_locations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    floor_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("parking_floors.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    code: Mapped[str] = mapped_column(String(30), nullable=False)
    zone_type: Mapped[str] = mapped_column(String(40), nullable=False, default="GENERAL")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    floor: Mapped["ParkingFloor"] = relationship("ParkingFloor", back_populates="zones")
    slots: Mapped[list["ParkingSlot"]] = relationship(
        "ParkingSlot", back_populates="zone", cascade="all, delete-orphan"
    )


class ParkingSlot(Base, TimestampMixin, TenantMixin):
    __tablename__ = "parking_slots"
    __table_args__ = (UniqueConstraint("location_id", "slot_number", name="uq_location_slot_number"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    location_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("parking_locations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    floor_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("parking_floors.id", ondelete="CASCADE"), nullable=False, index=True
    )
    zone_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("parking_zones.id", ondelete="CASCADE"), nullable=False, index=True
    )
    slot_number: Mapped[str] = mapped_column(String(40), nullable=False)
    slot_type: Mapped[str] = mapped_column(String(30), nullable=False, default=SlotType.STANDARD.value)
    base_hourly_rate: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("50.00"))
    occupancy_status: Mapped[str] = mapped_column(String(30), nullable=False, default=OccupancyStatus.VACANT.value)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    pricing_policy_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("pricing_policies.id", ondelete="SET NULL"), nullable=True, index=True
    )
    sensor_device_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hardware_devices.id", ondelete="SET NULL"), nullable=True
    )

    location: Mapped["ParkingLocation"] = relationship("ParkingLocation", back_populates="slots")
    zone: Mapped["ParkingZone"] = relationship("ParkingZone", back_populates="slots")


class PricingPolicy(Base, TimestampMixin, TenantMixin):
    __tablename__ = "pricing_policies"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    location_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("parking_locations.id", ondelete="CASCADE"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    slot_type: Mapped[str] = mapped_column(String(30), nullable=False, default=SlotType.STANDARD.value)
    base_hourly_rate: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("50.00"))
    peak_multiplier: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("1.25"))
    peak_start_hour: Mapped[int] = mapped_column(Integer, nullable=False, default=9)
    peak_end_hour: Mapped[int] = mapped_column(Integer, nullable=False, default=18)
    weekend_multiplier: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("1.15"))
    daily_max_cap: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    overstay_hourly_rate: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("80.00"))
    grace_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
