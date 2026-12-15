import uuid
from datetime import datetime, timedelta, timezone
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.core.websocket import publish_realtime_event
from app.models.enums import OccupancyStatus, ReservationStatus
from app.models.hardware import HardwareDevice, Notification, NotificationPreference
from app.models.parking import ParkingLocation, ParkingSlot
from app.models.reservation import Reservation

logger = get_logger("parkflow.notifications")


async def get_or_create_preferences(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    user_id: uuid.UUID,
) -> NotificationPreference:
    pref = (
        await db.execute(
            select(NotificationPreference).where(
                NotificationPreference.organization_id == organization_id,
                NotificationPreference.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if pref:
        return pref
    pref = NotificationPreference(organization_id=organization_id, user_id=user_id)
    db.add(pref)
    await db.commit()
    await db.refresh(pref)
    return pref


async def process_pending_email_notifications(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID | None = None,
    max_retries: int = 3,
) -> dict:
    """Process PENDING/FAILED email notifications with retry tracking."""
    stmt = select(Notification).where(
        Notification.email_status.in_(["PENDING", "FAILED"]),
        Notification.retry_count < max_retries,
    )
    if organization_id:
        stmt = stmt.where(Notification.organization_id == organization_id)

    rows = (await db.execute(stmt.order_by(Notification.created_at.asc()).limit(100))).scalars().all()
    sent = 0
    failed = 0
    skipped = 0

    for n in rows:
        if n.user_id:
            pref = (
                await db.execute(
                    select(NotificationPreference).where(
                        NotificationPreference.organization_id == n.organization_id,
                        NotificationPreference.user_id == n.user_id,
                    )
                )
            ).scalar_one_or_none()
            if pref and not pref.email_enabled:
                n.email_status = "SKIPPED"
                skipped += 1
                continue

        # Simulate SMTP/provider dispatch; honors metadata_json.simulate_email_failure for retry testing
        if isinstance(n.metadata_json, dict) and n.metadata_json.get("simulate_email_failure"):
            n.retry_count += 1
            n.email_status = "FAILED"
            n.last_error = "Simulated SMTP transient failure"
            failed += 1
        else:
            n.email_status = "SENT"
            n.last_error = None
            sent += 1
            logger.info(f"Dispatched email notification {n.id} ({n.category})")

    await db.commit()
    return {"processed": len(rows), "sent": sent, "failed": failed, "skipped": skipped}


async def evaluate_system_alerts(db: AsyncSession) -> dict:
    """Generate low-availability and device-offline alerts per organization."""
    now = datetime.now(timezone.utc)
    offline_cutoff = now - timedelta(minutes=5)
    low_avail_alerts = 0
    offline_alerts = 0

    # 1. Offline hardware devices
    stale_devices = (
        await db.execute(
            select(HardwareDevice).where(
                HardwareDevice.last_seen_at.is_not(None),
                HardwareDevice.last_seen_at < offline_cutoff,
                HardwareDevice.status == "ONLINE",
            )
        )
    ).scalars().all()
    for dev in stale_devices:
        dev.status = "OFFLINE"
        db.add(
            Notification(
                organization_id=dev.organization_id,
                user_id=None,
                title=f"Device Offline: {dev.name}",
                message=f"Hardware device {dev.device_code} has not reported a heartbeat in over 5 minutes.",
                category="DEVICE_OFFLINE",
                metadata_json={"device_id": str(dev.id), "location_id": str(dev.location_id)},
            )
        )
        await publish_realtime_event(
            dev.organization_id,
            "DEVICE_OFFLINE",
            {"device_id": str(dev.id), "device_code": dev.device_code, "location_id": str(dev.location_id)},
        )
        offline_alerts += 1

    # 2. Low availability per active location (<= 2 vacant slots)
    locations = (await db.execute(select(ParkingLocation).where(ParkingLocation.is_active.is_(True)))).scalars().all()
    for loc in locations:
        slots = (
            await db.execute(
                select(ParkingSlot).where(
                    ParkingSlot.location_id == loc.id,
                    ParkingSlot.is_active.is_(True),
                )
            )
        ).scalars().all()
        if not slots:
            continue
        vacant = sum(1 for s in slots if s.occupancy_status == OccupancyStatus.VACANT.value)
        if vacant <= 2:
            db.add(
                Notification(
                    organization_id=loc.organization_id,
                    user_id=None,
                    title=f"Low Availability: {loc.name}",
                    message=f"Only {vacant} of {len(slots)} slots currently vacant at {loc.name}.",
                    category="LOW_AVAILABILITY",
                    metadata_json={"location_id": str(loc.id), "vacant_slots": vacant, "total_slots": len(slots)},
                )
            )
            await publish_realtime_event(
                loc.organization_id,
                "LOW_AVAILABILITY",
                {"location_id": str(loc.id), "vacant_slots": vacant},
            )
            low_avail_alerts += 1

    await db.commit()
    return {"offline_alerts": offline_alerts, "low_availability_alerts": low_avail_alerts}
