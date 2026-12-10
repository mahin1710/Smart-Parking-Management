import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, enforce_location_scope, require_any_permission, require_permissions, require_tenant_id
from app.core.exceptions import ConflictException, ForbiddenException, NotFoundException
from app.core.security import sign_qr_token
from app.core.websocket import publish_realtime_event
from app.db.session import get_db
from app.models.enums import GateAction, PaymentStatus, QRTicketStatus, RefundStatus, ReservationStatus, UserRole
from app.models.hardware import Notification
from app.models.organization import Organization
from app.models.payment import Payment, Refund
from app.models.reservation import GateAccessLog, QRTicket, Reservation
from app.schemas.reservation import (
    GateAccessLogOut,
    GateVerifyRequest,
    GateVerifyResponse,
    HoldReservationRequest,
    ManualBarrierRequest,
    QRTicketOut,
    ReservationOut,
    WalkInCreateRequest,
)
from app.services.audit_service import record_audit
from app.services.reservation_service import (
    create_slot_hold,
    create_walk_in_reservation,
    verify_qr_entry,
    verify_qr_exit,
)

router = APIRouter(prefix="/reservations", tags=["Reservations & Gate Operations"])


@router.get("", response_model=list[ReservationOut])
async def list_reservations(
    location_id: uuid.UUID | None = None,
    status: str | None = None,
    ctx: AuthContext = Depends(require_permissions("reservations:read" if False else "locations:read")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    stmt = select(Reservation).where(Reservation.organization_id == org_id)
    if ctx.role == UserRole.CUSTOMER.value:
        stmt = stmt.where(Reservation.customer_id == ctx.user.id)
    if location_id:
        enforce_location_scope(ctx, location_id)
        stmt = stmt.where(Reservation.location_id == location_id)
    if status:
        stmt = stmt.where(Reservation.status == status)
    rows = (await db.execute(stmt.order_by(Reservation.created_at.desc()).limit(200))).scalars().all()
    return list(rows)


@router.post("/hold", response_model=ReservationOut, status_code=201)
async def hold_slot(
    payload: HoldReservationRequest,
    ctx: AuthContext = Depends(require_permissions("slots:read")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    enforce_location_scope(ctx, payload.location_id)
    return await create_slot_hold(
        db,
        organization_id=org_id,
        customer_id=ctx.user.id,
        location_id=payload.location_id,
        slot_id=payload.slot_id,
        vehicle_id=payload.vehicle_id,
        start_time=payload.start_time,
        end_time=payload.end_time,
        idempotency_key=payload.idempotency_key,
        notes=payload.notes,
    )


@router.post("/walk-in", status_code=201)
async def create_walk_in(
    payload: WalkInCreateRequest,
    ctx: AuthContext = Depends(require_permissions("gates:operate")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    enforce_location_scope(ctx, payload.location_id)
    res, signed_qr = await create_walk_in_reservation(
        db,
        organization_id=org_id,
        operator_user_id=ctx.user.id,
        location_id=payload.location_id,
        slot_id=payload.slot_id,
        license_plate=payload.license_plate,
        vehicle_type=payload.vehicle_type,
        estimated_hours=payload.estimated_hours,
    )
    return {"reservation": ReservationOut.model_validate(res), "qr_payload": signed_qr}


@router.post("/{reservation_id}/cancel", response_model=ReservationOut)
async def cancel_reservation(
    reservation_id: uuid.UUID,
    ctx: AuthContext = Depends(require_permissions("slots:read")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    res = (
        await db.execute(
            select(Reservation).where(Reservation.id == reservation_id, Reservation.organization_id == org_id)
        )
    ).scalar_one_or_none()
    if not res:
        raise NotFoundException("Reservation not found")
    if ctx.role == UserRole.CUSTOMER.value and res.customer_id != ctx.user.id:
        raise ForbiddenException("Cannot cancel another customer's reservation")
    if res.status not in (ReservationStatus.HELD.value, ReservationStatus.PAYMENT_PENDING.value, ReservationStatus.RESERVED.value):
        raise ConflictException(f"Cannot cancel reservation in state {res.status}")

    now = datetime.now(timezone.utc)
    res.status = ReservationStatus.CANCELLED.value
    tickets = (await db.execute(select(QRTicket).where(QRTicket.reservation_id == res.id))).scalars().all()
    for t in tickets:
        if t.status == QRTicketStatus.ACTIVE.value:
            t.status = QRTicketStatus.REVOKED.value
            t.revoked_at = now
            t.revoked_reason = "Reservation cancelled"

    # Configurable cancellation & refund policy from organization settings
    org = (await db.execute(select(Organization).where(Organization.id == org_id))).scalar_one()
    org_settings = org.settings_json or {}
    free_before_mins = int(org_settings.get("cancellation_free_before_minutes", 60))
    late_refund_pct = Decimal(str(org_settings.get("cancellation_late_refund_pct", 50)))

    succeeded_payment = (
        await db.execute(
            select(Payment).where(
                Payment.reservation_id == res.id,
                Payment.organization_id == org_id,
                Payment.status == PaymentStatus.SUCCEEDED.value,
            )
        )
    ).scalar_one_or_none()

    if succeeded_payment:
        start_utc = res.start_time if res.start_time.tzinfo else res.start_time.replace(tzinfo=timezone.utc)
        is_free_window = (start_utc - now) >= timedelta(minutes=free_before_mins)
        refund_pct = Decimal("100") if is_free_window else late_refund_pct
        refund_amount = (succeeded_payment.amount * refund_pct / Decimal("100")).quantize(Decimal("0.01"))
        if refund_amount > Decimal("0"):
            db.add(
                Refund(
                    organization_id=org_id,
                    payment_id=succeeded_payment.id,
                    reservation_id=res.id,
                    requested_by_user_id=ctx.user.id,
                    amount=refund_amount,
                    reason=f"Customer cancellation ({refund_pct}% policy refund)",
                    status=RefundStatus.REQUESTED.value,
                )
            )

    db.add(
        Notification(
            organization_id=org_id,
            user_id=res.customer_id or ctx.user.id,
            title="Reservation Cancelled",
            message=f"Reservation {res.booking_reference} has been cancelled.",
            category="RESERVATION",
            metadata_json={"reservation_id": str(res.id), "booking_reference": res.booking_reference},
        )
    )
    await db.commit()
    await db.refresh(res)
    await publish_realtime_event(
        org_id,
        "RESERVATION_CANCELLED",
        {"reservation_id": str(res.id), "slot_id": str(res.slot_id), "location_id": str(res.location_id)},
    )
    return res


@router.get("/{reservation_id}/qr", response_model=QRTicketOut)
async def get_reservation_qr(
    reservation_id: uuid.UUID,
    ctx: AuthContext = Depends(require_permissions("slots:read")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    res = (
        await db.execute(
            select(Reservation).where(Reservation.id == reservation_id, Reservation.organization_id == org_id)
        )
    ).scalar_one_or_none()
    if not res:
        raise NotFoundException("Reservation not found")
    if ctx.role == UserRole.CUSTOMER.value and res.customer_id != ctx.user.id:
        raise ForbiddenException("Cannot view another customer's QR ticket")

    ticket = (
        await db.execute(
            select(QRTicket).where(QRTicket.reservation_id == res.id).order_by(QRTicket.created_at.desc())
        )
    ).scalar_one_or_none()
    if not ticket:
        raise NotFoundException("QR ticket not issued yet")
    return QRTicketOut.model_validate(ticket)


@router.post("/gate/verify-entry", response_model=GateVerifyResponse)
async def gate_verify_entry(
    payload: GateVerifyRequest,
    ctx: AuthContext = Depends(require_permissions("gates:operate")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    enforce_location_scope(ctx, payload.location_id)
    result = await verify_qr_entry(
        db,
        organization_id=org_id,
        location_id=payload.location_id,
        qr_payload=payload.qr_payload,
        operator_user_id=ctx.user.id,
        device_id=payload.device_id,
        license_plate=payload.license_plate,
    )
    return GateVerifyResponse(**result)


@router.post("/gate/verify-exit", response_model=GateVerifyResponse)
async def gate_verify_exit(
    payload: GateVerifyRequest,
    ctx: AuthContext = Depends(require_permissions("gates:operate")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    enforce_location_scope(ctx, payload.location_id)
    result = await verify_qr_exit(
        db,
        organization_id=org_id,
        location_id=payload.location_id,
        qr_payload=payload.qr_payload,
        operator_user_id=ctx.user.id,
        device_id=payload.device_id,
        license_plate=payload.license_plate,
    )
    return GateVerifyResponse(**result)


@router.post("/gate/manual-open", response_model=GateAccessLogOut, status_code=201)
async def manual_barrier_open(
    payload: ManualBarrierRequest,
    ctx: AuthContext = Depends(require_permissions("gates:operate")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    enforce_location_scope(ctx, payload.location_id)
    log = GateAccessLog(
        organization_id=org_id,
        location_id=payload.location_id,
        device_id=payload.device_id,
        operator_user_id=ctx.user.id,
        action=GateAction.MANUAL_OPEN.value,
        reason=payload.reason,
        license_plate=payload.license_plate,
    )
    db.add(log)
    await record_audit(
        db,
        action="MANUAL_BARRIER_OPEN",
        resource_type="gate",
        resource_id=str(payload.location_id),
        organization_id=org_id,
        actor_user_id=ctx.user.id,
        details={"reason": payload.reason, "license_plate": payload.license_plate},
    )
    await db.commit()
    await db.refresh(log)
    return log


@router.get("/gate/logs", response_model=list[GateAccessLogOut])
async def list_gate_logs(
    location_id: uuid.UUID | None = None,
    ctx: AuthContext = Depends(require_any_permission("gates:operate", "gates:read")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    stmt = select(GateAccessLog).where(GateAccessLog.organization_id == org_id)
    if location_id:
        enforce_location_scope(ctx, location_id)
        stmt = stmt.where(GateAccessLog.location_id == location_id)
    rows = (await db.execute(stmt.order_by(GateAccessLog.created_at.desc()).limit(100))).scalars().all()
    return list(rows)
