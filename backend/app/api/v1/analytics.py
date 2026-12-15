import csv
import io
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, require_permissions, require_tenant_id
from app.core.exceptions import NotFoundException
from app.db.session import get_db
from app.models.enums import GateAction, OccupancyStatus, PaymentStatus, ReservationStatus
from app.models.hardware import AuditLog, HardwareDevice, Notification
from app.models.organization import Organization
from app.models.parking import ParkingLocation, ParkingSlot
from app.models.payment import Payment
from app.models.reservation import GateAccessLog, Reservation
from app.services.notification_service import get_or_create_preferences, process_pending_email_notifications

router = APIRouter(prefix="/analytics", tags=["Analytics, Notifications & Audit"])


class DashboardStats(BaseModel):
    total_locations: int
    total_slots: int
    available_slots: int
    reserved_slots: int
    occupied_slots: int
    held_slots: int
    vacant_slots: int
    occupancy_rate_pct: float
    active_reservations: int
    currently_parked_vehicles: int
    todays_reservations: int
    todays_revenue: Decimal
    total_revenue: Decimal
    recent_entries_count: int
    recent_exits_count: int
    currency: str = "BDT"
    online_devices: int


class NotificationPrefUpdate(BaseModel):
    in_app_enabled: bool | None = None
    email_enabled: bool | None = None
    booking_alerts: bool | None = None
    payment_alerts: bool | None = None
    gate_alerts: bool | None = None
    system_alerts: bool | None = None


@router.get("/dashboard", response_model=DashboardStats)
async def get_dashboard_stats(
    ctx: AuthContext = Depends(require_permissions("analytics:read")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    org = (await db.execute(select(Organization).where(Organization.id == org_id))).scalar_one()
    now = datetime.now(timezone.utc)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

    total_locations = (
        await db.execute(select(func.count(ParkingLocation.id)).where(ParkingLocation.organization_id == org_id))
    ).scalar_one()

    total_slots = (
        await db.execute(select(func.count(ParkingSlot.id)).where(ParkingSlot.organization_id == org_id))
    ).scalar_one()

    occupied_slots = (
        await db.execute(
            select(func.count(ParkingSlot.id)).where(
                ParkingSlot.organization_id == org_id,
                ParkingSlot.occupancy_status == OccupancyStatus.OCCUPIED.value,
            )
        )
    ).scalar_one()

    reserved_slots = (
        await db.execute(
            select(func.count(func.distinct(Reservation.slot_id))).where(
                Reservation.organization_id == org_id,
                Reservation.status == ReservationStatus.RESERVED.value,
            )
        )
    ).scalar_one()

    held_slots = (
        await db.execute(
            select(func.count(func.distinct(Reservation.slot_id))).where(
                Reservation.organization_id == org_id,
                Reservation.status.in_([ReservationStatus.HELD.value, ReservationStatus.PAYMENT_PENDING.value]),
            )
        )
    ).scalar_one()

    vacant_slots = max(total_slots - occupied_slots, 0)
    available_slots = max(total_slots - occupied_slots - reserved_slots - held_slots, 0)
    occupancy_rate = round((occupied_slots / total_slots * 100.0), 1) if total_slots > 0 else 0.0

    active_reservations = (
        await db.execute(
            select(func.count(Reservation.id)).where(
                Reservation.organization_id == org_id,
                Reservation.status.in_(
                    [
                        ReservationStatus.HELD.value,
                        ReservationStatus.PAYMENT_PENDING.value,
                        ReservationStatus.RESERVED.value,
                        ReservationStatus.OCCUPIED.value,
                    ]
                ),
            )
        )
    ).scalar_one()

    currently_parked = (
        await db.execute(
            select(func.count(Reservation.id)).where(
                Reservation.organization_id == org_id,
                Reservation.status == ReservationStatus.OCCUPIED.value,
            )
        )
    ).scalar_one()

    todays_reservations = (
        await db.execute(
            select(func.count(Reservation.id)).where(
                Reservation.organization_id == org_id,
                Reservation.created_at >= today_start,
            )
        )
    ).scalar_one()

    revenue_val = (
        await db.execute(
            select(func.coalesce(func.sum(Payment.amount), 0)).where(
                Payment.organization_id == org_id,
                Payment.status == PaymentStatus.SUCCEEDED.value,
            )
        )
    ).scalar_one()

    todays_revenue_val = (
        await db.execute(
            select(func.coalesce(func.sum(Payment.amount), 0)).where(
                Payment.organization_id == org_id,
                Payment.status == PaymentStatus.SUCCEEDED.value,
                Payment.created_at >= today_start,
            )
        )
    ).scalar_one()

    recent_entries_count = (
        await db.execute(
            select(func.count(GateAccessLog.id)).where(
                GateAccessLog.organization_id == org_id,
                GateAccessLog.action == GateAction.ENTRY_GRANTED.value,
                GateAccessLog.created_at >= today_start,
            )
        )
    ).scalar_one()

    recent_exits_count = (
        await db.execute(
            select(func.count(GateAccessLog.id)).where(
                GateAccessLog.organization_id == org_id,
                GateAccessLog.action == GateAction.EXIT_GRANTED.value,
                GateAccessLog.created_at >= today_start,
            )
        )
    ).scalar_one()

    online_devices = (
        await db.execute(
            select(func.count(HardwareDevice.id)).where(
                HardwareDevice.organization_id == org_id,
                HardwareDevice.status == "ONLINE",
            )
        )
    ).scalar_one()

    return DashboardStats(
        total_locations=total_locations,
        total_slots=total_slots,
        available_slots=available_slots,
        reserved_slots=reserved_slots,
        occupied_slots=occupied_slots,
        held_slots=held_slots,
        vacant_slots=vacant_slots,
        occupancy_rate_pct=occupancy_rate,
        active_reservations=active_reservations,
        currently_parked_vehicles=currently_parked,
        todays_reservations=todays_reservations,
        todays_revenue=Decimal(str(todays_revenue_val)),
        total_revenue=Decimal(str(revenue_val)),
        recent_entries_count=recent_entries_count,
        recent_exits_count=recent_exits_count,
        currency=org.currency,
        online_devices=online_devices,
    )


@router.get("/revenue-export")
async def export_revenue_csv(
    ctx: AuthContext = Depends(require_permissions("analytics:read")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    rows = (
        await db.execute(
            select(Payment)
            .where(Payment.organization_id == org_id)
            .order_by(Payment.created_at.desc())
        )
    ).scalars().all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Transaction ID", "Gateway", "Amount", "Currency", "Status", "Verified At"])
    for p in rows:
        writer.writerow([p.transaction_id, p.gateway, str(p.amount), p.currency, p.status, str(p.verified_at or "")])

    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=parkflow-revenue-report.csv"},
    )


@router.get("/notifications")
async def list_notifications(
    unread_only: bool = False,
    ctx: AuthContext = Depends(require_permissions("notifications:read")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    stmt = select(Notification).where(
        Notification.organization_id == org_id,
        (Notification.user_id == ctx.user.id) | (Notification.user_id.is_(None)),
    )
    if unread_only:
        stmt = stmt.where(Notification.is_read.is_(False))
    rows = (await db.execute(stmt.order_by(Notification.created_at.desc()).limit(50))).scalars().all()
    return [
        {
            "id": str(n.id),
            "title": n.title,
            "message": n.message,
            "category": n.category,
            "is_read": n.is_read,
            "email_status": n.email_status,
            "retry_count": n.retry_count,
            "metadata_json": n.metadata_json,
            "created_at": n.created_at,
        }
        for n in rows
    ]


@router.patch("/notifications/{notification_id}/read")
async def mark_notification_read(
    notification_id: uuid.UUID,
    is_read: bool = True,
    ctx: AuthContext = Depends(require_permissions("notifications:read")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    notif = (
        await db.execute(
            select(Notification).where(
                Notification.id == notification_id,
                Notification.organization_id == org_id,
                (Notification.user_id == ctx.user.id) | (Notification.user_id.is_(None)),
            )
        )
    ).scalar_one_or_none()
    if not notif:
        raise NotFoundException("Notification not found")
    notif.is_read = is_read
    await db.commit()
    return {"id": str(notif.id), "is_read": notif.is_read}


@router.post("/notifications/read-all")
async def mark_all_notifications_read(
    ctx: AuthContext = Depends(require_permissions("notifications:read")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    await db.execute(
        update(Notification)
        .where(
            Notification.organization_id == org_id,
            (Notification.user_id == ctx.user.id) | (Notification.user_id.is_(None)),
            Notification.is_read.is_(False),
        )
        .values(is_read=True)
    )
    await db.commit()
    return {"status": "ok"}


@router.get("/notifications/preferences")
async def get_notification_preferences(
    ctx: AuthContext = Depends(require_permissions("notifications:read")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    pref = await get_or_create_preferences(db, organization_id=org_id, user_id=ctx.user.id)
    return {
        "in_app_enabled": pref.in_app_enabled,
        "email_enabled": pref.email_enabled,
        "booking_alerts": pref.booking_alerts,
        "payment_alerts": pref.payment_alerts,
        "gate_alerts": pref.gate_alerts,
        "system_alerts": pref.system_alerts,
    }


@router.patch("/notifications/preferences")
async def update_notification_preferences(
    payload: NotificationPrefUpdate,
    ctx: AuthContext = Depends(require_permissions("notifications:read")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    pref = await get_or_create_preferences(db, organization_id=org_id, user_id=ctx.user.id)
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(pref, k, v)
    await db.commit()
    await db.refresh(pref)
    return {
        "in_app_enabled": pref.in_app_enabled,
        "email_enabled": pref.email_enabled,
        "booking_alerts": pref.booking_alerts,
        "payment_alerts": pref.payment_alerts,
        "gate_alerts": pref.gate_alerts,
        "system_alerts": pref.system_alerts,
    }


@router.post("/notifications/retry-emails")
async def retry_email_notifications(
    ctx: AuthContext = Depends(require_permissions("notifications:read")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    return await process_pending_email_notifications(db, organization_id=org_id)


@router.get("/audit-logs")
async def list_audit_logs(
    ctx: AuthContext = Depends(require_permissions("audit:read")),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(AuditLog)
    if not ctx.is_super_admin:
        org_id = require_tenant_id(ctx)
        stmt = stmt.where(AuditLog.organization_id == org_id)
    rows = (await db.execute(stmt.order_by(AuditLog.created_at.desc()).limit(100))).scalars().all()
    return [
        {
            "id": str(a.id),
            "organization_id": str(a.organization_id) if a.organization_id else None,
            "actor_user_id": str(a.actor_user_id) if a.actor_user_id else None,
            "action": a.action,
            "resource_type": a.resource_type,
            "resource_id": a.resource_id,
            "ip_address": a.ip_address,
            "details_json": a.details_json,
            "created_at": a.created_at,
        }
        for a in rows
    ]
