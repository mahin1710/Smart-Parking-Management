import uuid
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, enforce_location_scope, require_permissions, require_tenant_id
from app.core.exceptions import BadRequestException, ConflictException, NotFoundException, UnauthorizedException
from app.core.security import generate_secure_token, hash_token
from app.core.websocket import publish_realtime_event
from app.db.session import get_db
from app.models.enums import HardwareCommandStatus, HardwareDeviceStatus, OccupancyStatus, ReservationStatus
from app.models.hardware import AuditLog, HardwareCommand, HardwareDevice, HardwareEvent, Notification
from app.models.parking import ParkingSlot
from app.models.reservation import Reservation
from app.services.hardware_adapter import get_device_adapter
from app.services.reservation_service import verify_qr_entry, verify_qr_exit
from app.services.subscription_service import enforce_subscription_quota

router = APIRouter(prefix="/hardware", tags=["Hardware & IoT Integration"])


class DeviceCreate(BaseModel):
    location_id: uuid.UUID
    name: str = Field(min_length=2, max_length=120)
    device_code: str = Field(min_length=3, max_length=64)
    device_type: str
    firmware_version: str | None = "v1.0.0"
    config_json: dict = Field(default_factory=dict)


class DeviceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    location_id: uuid.UUID | None = None
    status: str | None = None
    firmware_version: str | None = None
    config_json: dict | None = None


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
    metadata_json: dict = {}

    model_config = {"from_attributes": True}


class DeviceHeartbeatRequest(BaseModel):
    firmware_version: str | None = None
    telemetry: dict = Field(default_factory=dict)


class SensorEventRequest(BaseModel):
    slot_id: uuid.UUID
    occupied: bool
    sensor_type: str = "ULTRASONIC"


class HardwareGateScanRequest(BaseModel):
    direction: str = Field(pattern="^(ENTRY|EXIT)$")
    qr_payload: str
    license_plate: str | None = None


class HardwareCommandCreate(BaseModel):
    device_id: uuid.UUID
    command_type: str = Field(pattern="^(OPEN_BARRIER|CLOSE_BARRIER|REBOOT|SYNC_CONFIG)$")
    reservation_id: uuid.UUID | None = None
    payload_json: dict = Field(default_factory=dict)
    ttl_seconds: int = Field(default=30, ge=5, le=300)


class HardwareCommandAck(BaseModel):
    success: bool
    error_message: str | None = None


class HardwareCommandOut(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    location_id: uuid.UUID
    device_id: uuid.UUID
    reservation_id: uuid.UUID | None
    command_type: str
    status: str
    payload_json: dict
    acknowledged_at: datetime | None
    expires_at: datetime | None
    error_message: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class HardwareEventOut(BaseModel):
    id: uuid.UUID
    device_id: uuid.UUID
    location_id: uuid.UUID
    slot_id: uuid.UUID | None
    event_type: str
    nonce: str | None
    reconciled_status: str | None
    payload_json: dict
    created_at: datetime

    model_config = {"from_attributes": True}


async def authenticate_device(
    x_device_code: str = Header(..., alias="X-Device-Code"),
    x_device_token: str = Header(..., alias="X-Device-Token"),
    x_device_nonce: str | None = Header(default=None, alias="X-Device-Nonce"),
    x_device_timestamp: str | None = Header(default=None, alias="X-Device-Timestamp"),
    db: AsyncSession = Depends(get_db),
) -> HardwareDevice:
    device = (
        await db.execute(select(HardwareDevice).where(HardwareDevice.device_code == x_device_code))
    ).scalar_one_or_none()
    if not device or device.secret_hash != hash_token(x_device_token):
        raise UnauthorizedException("Invalid hardware device credentials")

    if x_device_timestamp:
        try:
            ts = datetime.fromisoformat(x_device_timestamp.replace("Z", "+00:00"))
            if abs((datetime.now(timezone.utc) - ts).total_seconds()) > 300:
                raise UnauthorizedException("Stale hardware request timestamp")
        except UnauthorizedException:
            raise
        except Exception:
            raise BadRequestException("Invalid X-Device-Timestamp format")

    if x_device_nonce:
        dup = (
            await db.execute(
                select(HardwareEvent).where(
                    HardwareEvent.device_id == device.id,
                    HardwareEvent.nonce == x_device_nonce,
                )
            )
        ).scalar_one_or_none()
        if dup:
            raise ConflictException("Hardware request replay detected (duplicate nonce)")

    device._request_nonce = x_device_nonce  # type: ignore[attr-defined]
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
    await enforce_subscription_quota(db, org_id, "devices")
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
        metadata_json={"config": payload.config_json},
    )
    db.add(device)
    await db.commit()
    await db.refresh(device)
    return {"device": DeviceOut.model_validate(device), "device_secret": raw_secret}


@router.patch("/devices/{device_id}", response_model=DeviceOut)
async def update_device(
    device_id: uuid.UUID,
    payload: DeviceUpdate,
    ctx: AuthContext = Depends(require_permissions("hardware:write")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    device = (
        await db.execute(
            select(HardwareDevice).where(HardwareDevice.id == device_id, HardwareDevice.organization_id == org_id)
        )
    ).scalar_one_or_none()
    if not device:
        raise NotFoundException("Hardware device not found")
    enforce_location_scope(ctx, device.location_id)

    if payload.name is not None:
        device.name = payload.name
    if payload.location_id is not None:
        enforce_location_scope(ctx, payload.location_id)
        device.location_id = payload.location_id
    if payload.status is not None:
        device.status = payload.status
    if payload.firmware_version is not None:
        device.firmware_version = payload.firmware_version
    if payload.config_json is not None:
        device.metadata_json = {**(device.metadata_json or {}), "config": payload.config_json}

    await db.commit()
    await db.refresh(device)
    return device


@router.get("/devices/{device_id}/events", response_model=list[HardwareEventOut])
async def list_device_events(
    device_id: uuid.UUID,
    ctx: AuthContext = Depends(require_permissions("hardware:read")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    rows = (
        await db.execute(
            select(HardwareEvent)
            .where(HardwareEvent.device_id == device_id, HardwareEvent.organization_id == org_id)
            .order_by(HardwareEvent.created_at.desc())
            .limit(100)
        )
    ).scalars().all()
    return list(rows)


@router.get("/commands", response_model=list[HardwareCommandOut])
async def list_hardware_commands(
    status: str | None = None,
    ctx: AuthContext = Depends(require_permissions("hardware:read")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    stmt = select(HardwareCommand).where(HardwareCommand.organization_id == org_id)
    if status:
        stmt = stmt.where(HardwareCommand.status == status)
    rows = (await db.execute(stmt.order_by(HardwareCommand.created_at.desc()).limit(100))).scalars().all()
    return list(rows)


@router.post("/commands", response_model=HardwareCommandOut, status_code=201)
async def dispatch_hardware_command(
    payload: HardwareCommandCreate,
    ctx: AuthContext = Depends(require_permissions("gates:operate")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    device = (
        await db.execute(
            select(HardwareDevice).where(HardwareDevice.id == payload.device_id, HardwareDevice.organization_id == org_id)
        )
    ).scalar_one_or_none()
    if not device:
        raise NotFoundException("Hardware device not found")
    enforce_location_scope(ctx, device.location_id)

    now = datetime.now(timezone.utc)
    cmd = HardwareCommand(
        organization_id=org_id,
        location_id=device.location_id,
        device_id=device.id,
        reservation_id=payload.reservation_id,
        command_type=payload.command_type,
        status=HardwareCommandStatus.PENDING.value,
        payload_json=payload.payload_json,
        expires_at=now + timedelta(seconds=payload.ttl_seconds),
    )
    db.add(cmd)
    await db.flush()

    adapter = get_device_adapter(device.device_type)
    dispatch_info = await adapter.send_command(
        device_code=device.device_code,
        organization_id=str(org_id),
        location_id=str(device.location_id),
        command_id=str(cmd.id),
        command_type=cmd.command_type,
        payload=cmd.payload_json,
    )
    cmd.payload_json = {**cmd.payload_json, "dispatch": dispatch_info}
    await db.commit()
    await db.refresh(cmd)
    return cmd


@router.post("/commands/{command_id}/ack", response_model=HardwareCommandOut)
async def acknowledge_hardware_command(
    command_id: uuid.UUID,
    payload: HardwareCommandAck,
    device: HardwareDevice = Depends(authenticate_device),
    db: AsyncSession = Depends(get_db),
):
    cmd = (
        await db.execute(
            select(HardwareCommand).where(
                HardwareCommand.id == command_id,
                HardwareCommand.device_id == device.id,
            )
        )
    ).scalar_one_or_none()
    if not cmd:
        raise NotFoundException("Hardware command not found for this device")

    now = datetime.now(timezone.utc)
    if cmd.expires_at:
        exp = cmd.expires_at if cmd.expires_at.tzinfo else cmd.expires_at.replace(tzinfo=timezone.utc)
        if exp < now and cmd.status == HardwareCommandStatus.PENDING.value:
            cmd.status = HardwareCommandStatus.TIMED_OUT.value
            await db.commit()
            raise ConflictException("Command timed out before acknowledgment")

    cmd.status = HardwareCommandStatus.ACKNOWLEDGED.value if payload.success else HardwareCommandStatus.FAILED.value
    cmd.acknowledged_at = now
    cmd.error_message = payload.error_message
    device.status = HardwareDeviceStatus.ONLINE.value
    device.last_seen_at = now

    db.add(
        HardwareEvent(
            organization_id=device.organization_id,
            location_id=device.location_id,
            device_id=device.id,
            event_type="COMMAND_ACK",
            nonce=getattr(device, "_request_nonce", None),
            reconciled_status=cmd.status,
            payload_json={"command_id": str(cmd.id), "success": payload.success, "error": payload.error_message},
        )
    )
    await db.commit()
    await db.refresh(cmd)
    await publish_realtime_event(
        device.organization_id,
        "HARDWARE_COMMAND_ACK",
        {"command_id": str(cmd.id), "device_id": str(device.id), "status": cmd.status},
    )
    return cmd


@router.post("/commands/expire-timeouts")
async def expire_timed_out_commands(
    ctx: AuthContext = Depends(require_permissions("gates:operate")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    now = datetime.now(timezone.utc)
    res = await db.execute(
        update(HardwareCommand)
        .where(
            HardwareCommand.organization_id == org_id,
            HardwareCommand.status == HardwareCommandStatus.PENDING.value,
            HardwareCommand.expires_at.is_not(None),
            HardwareCommand.expires_at < now,
        )
        .values(status=HardwareCommandStatus.TIMED_OUT.value)
    )
    await db.commit()
    return {"timed_out": res.rowcount or 0}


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
    db.add(
        HardwareEvent(
            organization_id=device.organization_id,
            location_id=device.location_id,
            device_id=device.id,
            event_type="HEARTBEAT",
            nonce=getattr(device, "_request_nonce", None),
            payload_json=payload.telemetry,
        )
    )
    await db.commit()
    await db.refresh(device)
    return device


@router.post("/disconnect", response_model=DeviceOut)
async def device_disconnect(
    device: HardwareDevice = Depends(authenticate_device),
    db: AsyncSession = Depends(get_db),
):
    device.status = HardwareDeviceStatus.OFFLINE.value
    db.add(
        HardwareEvent(
            organization_id=device.organization_id,
            location_id=device.location_id,
            device_id=device.id,
            event_type="DISCONNECTED",
            nonce=getattr(device, "_request_nonce", None),
            payload_json={"reason": "Device reported disconnect"},
        )
    )
    await db.commit()
    await db.refresh(device)
    await publish_realtime_event(
        device.organization_id,
        "DEVICE_OFFLINE",
        {"device_id": str(device.id), "device_code": device.device_code},
    )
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

    # Reconcile sensor state against reservation state without mutating reservations
    active_occupied_res = (
        await db.execute(
            select(Reservation).where(
                Reservation.slot_id == slot.id,
                Reservation.status == ReservationStatus.OCCUPIED.value,
            )
        )
    ).scalar_one_or_none()

    reconciled = "MATCHED"
    if payload.occupied and not active_occupied_res:
        reconciled = "MISMATCH_UNBOOKED_OCCUPANCY"
    elif not payload.occupied and active_occupied_res:
        reconciled = "MISMATCH_EARLY_VACANCY"

    db.add(
        HardwareEvent(
            organization_id=device.organization_id,
            location_id=device.location_id,
            device_id=device.id,
            slot_id=slot.id,
            event_type="SENSOR_OCCUPIED" if payload.occupied else "SENSOR_VACANT",
            nonce=getattr(device, "_request_nonce", None),
            reconciled_status=reconciled,
            payload_json={"sensor_type": payload.sensor_type, "occupied": payload.occupied},
        )
    )

    if reconciled != "MATCHED":
        db.add(
            Notification(
                organization_id=device.organization_id,
                user_id=None,
                title=f"Sensor Reconciliation Alert: {slot.slot_number}",
                message=f"Sensor reported {slot.occupancy_status} on {slot.slot_number} ({reconciled}).",
                category="SENSOR_MISMATCH",
                metadata_json={"slot_id": str(slot.id), "reconciled": reconciled},
            )
        )

    await db.commit()

    await publish_realtime_event(
        device.organization_id,
        "SENSOR_UPDATE",
        {"slot_id": str(slot.id), "occupancy_status": slot.occupancy_status, "reconciled": reconciled},
    )
    return {"slot_id": str(slot.id), "occupancy_status": slot.occupancy_status, "reconciled": reconciled}


@router.post("/gate-scan")
async def hardware_gate_scan(
    payload: HardwareGateScanRequest,
    device: HardwareDevice = Depends(authenticate_device),
    db: AsyncSession = Depends(get_db),
):
    device.status = HardwareDeviceStatus.ONLINE.value
    device.last_seen_at = datetime.now(timezone.utc)

    if payload.direction == "ENTRY":
        result = await verify_qr_entry(
            db,
            organization_id=device.organization_id,
            location_id=device.location_id,
            qr_payload=payload.qr_payload,
            device_id=device.id,
            license_plate=payload.license_plate,
        )
    else:
        result = await verify_qr_exit(
            db,
            organization_id=device.organization_id,
            location_id=device.location_id,
            qr_payload=payload.qr_payload,
            device_id=device.id,
            license_plate=payload.license_plate,
        )

    command_id: str | None = None
    if result.get("granted"):
        cmd = HardwareCommand(
            organization_id=device.organization_id,
            location_id=device.location_id,
            device_id=device.id,
            reservation_id=result.get("reservation_id"),
            command_type="OPEN_BARRIER",
            status=HardwareCommandStatus.PENDING.value,
            payload_json={"direction": payload.direction, "booking_reference": result.get("booking_reference")},
            expires_at=datetime.now(timezone.utc) + timedelta(seconds=30),
        )
        db.add(cmd)
        await db.flush()
        command_id = str(cmd.id)

    db.add(
        HardwareEvent(
            organization_id=device.organization_id,
            location_id=device.location_id,
            device_id=device.id,
            slot_id=result.get("slot_id"),
            event_type="GATE_SCAN",
            nonce=getattr(device, "_request_nonce", None),
            reconciled_status="AUTHORIZED" if result.get("granted") else "DENIED",
            payload_json={"direction": payload.direction, "command_id": command_id},
        )
    )
    await db.commit()
    return {**result, "command_id": command_id, "gate_status": "PENDING_ACK" if command_id else "DENIED"}
