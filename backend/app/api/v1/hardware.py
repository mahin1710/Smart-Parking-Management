import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, enforce_location_scope, require_permissions, require_tenant_id
from app.core.exceptions import ConflictException, NotFoundException, UnauthorizedException
from app.core.security import generate_secure_token, hash_token
from app.core.websocket import publish_realtime_event
from app.db.session import get_db
from app.models.enums import HardwareDeviceStatus, OccupancyStatus
from app.models.hardware import HardwareDevice
from app.models.parking import ParkingSlot
from app.services.reservation_service import verify_qr_entry, verify_qr_exit

router = APIRouter(prefix="/hardware", tags=["Hardware & IoT Integration"])


class DeviceCreate(BaseModel):
    location_id: uuid.UUID
    name: str = Field(min_length=2, max_length=120)
    device_code: str = Field(min_length=3, max_length=64)
    device_type: str
    firmware_version: str | None = "v1.0.0"


class DeviceOut(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    location_id: uuid.UUID
    name: str
    device_code: str
    device_type: str
    status: str
    last_seen_at: datetime | None
    firmware_version: str | None

    model_config = {"from_attributes": True}


class DeviceHeartbeatRequest(BaseModel):
    firmware_version: str | None = None
    telemetry: dict = Field(default_factory=dict)


class SensorEventRequest(BaseModel):
    slot_id: uuid.UUID
    occupied: bool


class HardwareGateScanRequest(BaseModel):
    direction: str = Field(pattern="^(ENTRY|EXIT)$")
    qr_payload: str
    license_plate: str | None = None


async def authenticate_device(
    x_device_code: str = Header(..., alias="X-Device-Code"),
    x_device_token: str = Header(..., alias="X-Device-Token"),
    db: AsyncSession = Depends(get_db),
) -> HardwareDevice:
    device = (
        await db.execute(select(HardwareDevice).where(HardwareDevice.device_code == x_device_code))
    ).scalar_one_or_none()
    if not device or device.secret_hash != hash_token(x_device_token):
        raise UnauthorizedException("Invalid hardware device credentials")
    return device


@router.get("/devices", response_model=list[DeviceOut])
async def list_devices(
    ctx: AuthContext = Depends(require_permissions("hardware:read")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    rows = (
        await db.execute(select(HardwareDevice).where(HardwareDevice.organization_id == org_id))
    ).scalars().all()
    return list(rows)


@router.post("/devices", status_code=201)
async def register_device(
    payload: DeviceCreate,
    ctx: AuthContext = Depends(require_permissions("hardware:write")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    enforce_location_scope(ctx, payload.location_id)
    existing = (
        await db.execute(select(HardwareDevice).where(HardwareDevice.device_code == payload.device_code))
    ).scalar_one_or_none()
    if existing:
        raise ConflictException("Device code already exists")
    raw_secret = generate_secure_token(24)
    device = HardwareDevice(
        organization_id=org_id,
        location_id=payload.location_id,
        name=payload.name,
        device_code=payload.device_code,
        device_type=payload.device_type,
        secret_hash=hash_token(raw_secret),
        status=HardwareDeviceStatus.OFFLINE.value,
        firmware_version=payload.firmware_version,
    )
    db.add(device)
    await db.commit()
    await db.refresh(device)
    return {"device": DeviceOut.model_validate(device), "device_secret": raw_secret}


@router.post("/heartbeat", response_model=DeviceOut)
async def device_heartbeat(
    payload: DeviceHeartbeatRequest,
    device: HardwareDevice = Depends(authenticate_device),
    db: AsyncSession = Depends(get_db),
):
    device.status = HardwareDeviceStatus.ONLINE.value
    device.last_seen_at = datetime.now(timezone.utc)
    if payload.firmware_version:
        device.firmware_version = payload.firmware_version
    device.metadata_json = {**(device.metadata_json or {}), "telemetry": payload.telemetry}
    await db.commit()
    await db.refresh(device)
    return device


@router.post("/sensor-event")
async def sensor_occupancy_event(
    payload: SensorEventRequest,
    device: HardwareDevice = Depends(authenticate_device),
    db: AsyncSession = Depends(get_db),
):
    slot = (
        await db.execute(
            select(ParkingSlot).where(
                ParkingSlot.id == payload.slot_id,
                ParkingSlot.organization_id == device.organization_id,
            )
        )
    ).scalar_one_or_none()
    if not slot:
        raise NotFoundException("Slot not found for device organization")

    slot.occupancy_status = OccupancyStatus.OCCUPIED.value if payload.occupied else OccupancyStatus.VACANT.value
    device.status = HardwareDeviceStatus.ONLINE.value
    device.last_seen_at = datetime.now(timezone.utc)
    await db.commit()

    await publish_realtime_event(
        device.organization_id,
        "SLOT_OCCUPANCY_UPDATED",
        {
            "slot_id": str(slot.id),
            "location_id": str(slot.location_id),
            "occupancy_status": slot.occupancy_status,
            "device_code": device.device_code,
        },
    )
    return {"slot_id": str(slot.id), "occupancy_status": slot.occupancy_status}


@router.post("/gate-scan")
async def hardware_gate_scan(
    payload: HardwareGateScanRequest,
    device: HardwareDevice = Depends(authenticate_device),
    db: AsyncSession = Depends(get_db),
):
    device.status = HardwareDeviceStatus.ONLINE.value
    device.last_seen_at = datetime.now(timezone.utc)
    if payload.direction == "ENTRY":
        return await verify_qr_entry(
            db,
            organization_id=device.organization_id,
            location_id=device.location_id,
            qr_payload=payload.qr_payload,
            device_id=device.id,
            license_plate=payload.license_plate,
        )
    return await verify_qr_exit(
        db,
        organization_id=device.organization_id,
        location_id=device.location_id,
        qr_payload=payload.qr_payload,
        device_id=device.id,
        license_plate=payload.license_plate,
    )
