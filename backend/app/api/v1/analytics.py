import csv
import io
import uuid
from decimal import Decimal
from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, require_permissions, require_tenant_id
from app.db.session import get_db
from app.models.enums import OccupancyStatus, PaymentStatus, ReservationStatus
from app.models.hardware import AuditLog, HardwareDevice, Notification
from app.models.parking import ParkingLocation, ParkingSlot
from app.models.payment import Payment
from app.models.reservation import Reservation

router = APIRouter(prefix="/analytics", tags=["Analytics, Notifications & Audit"])


class DashboardStats(BaseModel):
    total_locations: int
    total_slots: int
    occupied_slots: int
    vacant_slots: int
    occupancy_rate_pct: float
    active_reservations: int
    total_revenue: Decimal
    currency: str = "BDT"
    online_devices: int


@router.get("/dashboard", response_model=DashboardStats)
async def get_dashboard_stats(
    ctx: AuthContext = Depends(require_permissions("analytics:read")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)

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

    vacant_slots = max(total_slots - occupied_slots, 0)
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

    revenue_val = (
        await db.execute(
            select(func.coalesce(func.sum(Payment.amount), 0)).where(
                Payment.organization_id == org_id,
                Payment.status == PaymentStatus.SUCCEEDED.value,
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
        occupied_slots=occupied_slots,
        vacant_slots=vacant_slots,
        occupancy_rate_pct=occupancy_rate,
        active_reservations=active_reservations,
        total_revenue=Decimal(str(revenue_val)),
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
    ctx: AuthContext = Depends(require_permissions("notifications:read")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    rows = (
        await db.execute(
            select(Notification)
            .where(
                Notification.organization_id == org_id,
                (Notification.user_id == ctx.user.id) | (Notification.user_id.is_(None)),
            )
            .order_by(Notification.created_at.desc())
            .limit(50)
        )
    ).scalars().all()
    return [
        {
            "id": str(n.id),
            "title": n.title,
            "message": n.message,
            "category": n.category,
            "is_read": n.is_read,
            "metadata_json": n.metadata_json,
            "created_at": n.created_at,
        }
        for n in rows
    ]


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
