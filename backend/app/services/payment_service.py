import secrets
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestException, ConflictException, NotFoundException
from app.core.websocket import publish_realtime_event
from app.models.auth import User
from app.models.enums import PaymentGateway, PaymentStatus, RefundStatus, ReservationStatus
from app.models.hardware import Notification
from app.models.organization import Organization
from app.models.payment import Payment, Refund
from app.models.reservation import Reservation
from app.services.audit_service import record_audit
from app.services.payment_gateway import SSLCommerzAdapter
from app.services.reservation_service import issue_qr_ticket_for_reservation


async def initiate_reservation_payment(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    user: User,
    reservation_id: uuid.UUID,
    idempotency_key: str,
    gateway: str = PaymentGateway.SSLCOMMERZ.value,
) -> dict:
    # Idempotency check
    existing = (
        await db.execute(select(Payment).where(Payment.idempotency_key == idempotency_key))
    ).scalar_one_or_none()
    if existing:
        return {
            "payment_id": existing.id,
            "transaction_id": existing.transaction_id,
            "gateway": existing.gateway,
            "amount": existing.amount,
            "currency": existing.currency,
            "status": existing.status,
            "gateway_url": existing.raw_response_json.get("GatewayPageURL"),
            "is_mock_mode": bool(existing.raw_response_json.get("mock_mode", False)),
        }

    res = (
        await db.execute(
            select(Reservation)
            .where(Reservation.id == reservation_id, Reservation.organization_id == organization_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if not res:
        raise NotFoundException("Reservation not found")

    if res.status not in (ReservationStatus.HELD.value, ReservationStatus.PAYMENT_PENDING.value):
        raise ConflictException(f"Reservation in state {res.status} cannot be paid")

    already_paid = (
        await db.execute(
            select(Payment).where(
                Payment.reservation_id == reservation_id,
                Payment.status == PaymentStatus.SUCCEEDED.value,
            )
        )
    ).scalar_one_or_none()
    if already_paid:
        raise ConflictException("Reservation is already paid")

    now = datetime.now(timezone.utc)
    if res.hold_expires_at:
        exp = res.hold_expires_at if res.hold_expires_at.tzinfo else res.hold_expires_at.replace(tzinfo=timezone.utc)
        if exp < now:
            res.status = ReservationStatus.EXPIRED.value
            await db.commit()
            raise ConflictException("Slot hold has expired. Please start a new booking.")

    res.status = ReservationStatus.PAYMENT_PENDING.value
    tran_id = f"PF-{secrets.token_hex(6).upper()}"

    adapter = SSLCommerzAdapter()
    gw_resp = await adapter.initiate_payment(
        transaction_id=tran_id,
        amount=res.estimated_amount,
        currency=res.currency,
        customer_name=user.full_name,
        customer_email=user.email,
        customer_phone=user.phone or "+8801700000000",
        product_name=f"PARKFLOW Booking {res.booking_reference}",
    )

    payment = Payment(
        organization_id=organization_id,
        reservation_id=res.id,
        idempotency_key=idempotency_key,
        gateway=gateway,
        transaction_id=tran_id,
        amount=res.estimated_amount,
        currency=res.currency,
        status=PaymentStatus.PENDING.value,
        raw_response_json=gw_resp,
    )
    db.add(payment)
    await db.commit()
    await db.refresh(payment)

    return {
        "payment_id": payment.id,
        "transaction_id": payment.transaction_id,
        "gateway": payment.gateway,
        "amount": payment.amount,
        "currency": payment.currency,
        "status": payment.status,
        "gateway_url": gw_resp.get("GatewayPageURL"),
        "is_mock_mode": bool(gw_resp.get("mock_mode", False)),
    }


async def verify_and_complete_payment(
    db: AsyncSession,
    *,
    transaction_id: str,
    val_id: str,
) -> dict:
    payment = (
        await db.execute(select(Payment).where(Payment.transaction_id == transaction_id).with_for_update())
    ).scalar_one_or_none()
    if not payment:
        raise NotFoundException("Payment transaction not found")

    if payment.status == PaymentStatus.SUCCEEDED.value:
        # Idempotent callback handling
        return {"payment": payment, "qr_payload": None, "already_processed": True}

    adapter = SSLCommerzAdapter()
    verification = await adapter.verify_payment(
        transaction_id=transaction_id,
        val_id=val_id,
        expected_amount=payment.amount,
    )

    res = (
        await db.execute(select(Reservation).where(Reservation.id == payment.reservation_id).with_for_update())
    ).scalar_one()

    if not verification.get("verified"):
        payment.status = PaymentStatus.FAILED.value
        payment.raw_response_json = {**payment.raw_response_json, "verification": verification}
        res.status = ReservationStatus.CANCELLED.value
        await db.commit()
        raise BadRequestException("Gateway payment verification failed")

    now = datetime.now(timezone.utc)
    payment.status = PaymentStatus.SUCCEEDED.value
    payment.gateway_val_id = val_id
    payment.verified_at = now
    payment.raw_response_json = {**payment.raw_response_json, "verification": verification}

    res.status = ReservationStatus.RESERVED.value
    res.hold_expires_at = None

    _, signed_qr = await issue_qr_ticket_for_reservation(db, res)

    if res.customer_id:
        db.add(
            Notification(
                organization_id=res.organization_id,
                user_id=res.customer_id,
                title="Payment Confirmed & QR Ticket Ready",
                message=f"Your booking {res.booking_reference} is confirmed. QR: {signed_qr}",
                category="PAYMENT",
                metadata_json={"reservation_id": str(res.id), "qr_payload": signed_qr},
            )
        )

    await record_audit(
        db,
        action="PAYMENT_VERIFIED",
        resource_type="payment",
        resource_id=str(payment.id),
        organization_id=payment.organization_id,
        details={"transaction_id": transaction_id, "amount": str(payment.amount)},
    )
    await db.commit()
    await db.refresh(payment)

    await publish_realtime_event(
        payment.organization_id,
        "PAYMENT_SUCCEEDED",
        {
            "payment_id": str(payment.id),
            "reservation_id": str(res.id),
            "amount": str(payment.amount),
        },
    )
    return {"payment": payment, "qr_payload": signed_qr, "already_processed": False}


async def request_refund(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    user_id: uuid.UUID,
    payment_id: uuid.UUID,
    amount: Decimal,
    reason: str,
) -> Refund:
    payment = (
        await db.execute(
            select(Payment).where(Payment.id == payment_id, Payment.organization_id == organization_id)
        )
    ).scalar_one_or_none()
    if not payment:
        raise NotFoundException("Payment not found")
    if payment.status != PaymentStatus.SUCCEEDED.value:
        raise ConflictException("Only succeeded payments can be refunded")
    if amount > payment.amount:
        raise BadRequestException("Refund amount cannot exceed original payment amount")

    existing_refund_sum = (
        await db.execute(
            select(func.coalesce(func.sum(Refund.amount), Decimal("0.00"))).where(
                Refund.payment_id == payment.id,
                Refund.status.in_(
                    [
                        RefundStatus.REQUESTED.value,
                        RefundStatus.APPROVED.value,
                        RefundStatus.PROCESSING.value,
                        RefundStatus.COMPLETED.value,
                    ]
                ),
            )
        )
    ).scalar_one()
    if Decimal(str(existing_refund_sum)) + amount > payment.amount:
        raise ConflictException("Total refund requests exceed remaining refundable payment balance")

    refund = Refund(
        organization_id=organization_id,
        payment_id=payment.id,
        reservation_id=payment.reservation_id,
        requested_by_user_id=user_id,
        amount=amount,
        reason=reason,
        status=RefundStatus.REQUESTED.value,
    )
    db.add(refund)
    await db.commit()
    await db.refresh(refund)
    return refund


async def handle_gateway_callback(
    db: AsyncSession,
    *,
    transaction_id: str,
    status: str,
    val_id: str | None = None,
) -> dict:
    """Process gateway callback server-side; never trust client success without gateway verification."""
    if status == "success":
        if not val_id:
            raise BadRequestException("Missing val_id for server-side payment verification")
        return await verify_and_complete_payment(db, transaction_id=transaction_id, val_id=val_id)

    payment = (
        await db.execute(select(Payment).where(Payment.transaction_id == transaction_id).with_for_update())
    ).scalar_one_or_none()
    if not payment:
        raise NotFoundException("Payment transaction not found")

    if payment.status == PaymentStatus.SUCCEEDED.value:
        return {"payment": payment, "qr_payload": None, "already_processed": True}

    new_pay_status = PaymentStatus.FAILED.value if status == "fail" else PaymentStatus.CANCELLED.value
    payment.status = new_pay_status

    res = (
        await db.execute(select(Reservation).where(Reservation.id == payment.reservation_id).with_for_update())
    ).scalar_one_or_none()
    if res and res.status in (ReservationStatus.HELD.value, ReservationStatus.PAYMENT_PENDING.value):
        res.status = ReservationStatus.CANCELLED.value

    await record_audit(
        db,
        action=f"PAYMENT_{new_pay_status}",
        resource_type="payment",
        resource_id=str(payment.id),
        organization_id=payment.organization_id,
        details={"transaction_id": transaction_id, "callback_status": status},
    )
    await db.commit()
    await db.refresh(payment)
    return {"payment": payment, "qr_payload": None, "already_processed": False}


async def reconcile_pending_payments(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    actor_user_id: uuid.UUID,
) -> dict:
    """Reconcile pending/initiated payments against gateway or expired reservations."""
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(minutes=30)
    pending_rows = (
        await db.execute(
            select(Payment).where(
                Payment.organization_id == organization_id,
                Payment.status.in_([PaymentStatus.INITIATED.value, PaymentStatus.PENDING.value]),
            )
        )
    ).scalars().all()

    reconciled_succeeded = 0
    marked_failed = 0
    details: list[dict] = []

    for p in pending_rows:
        res = (await db.execute(select(Reservation).where(Reservation.id == p.reservation_id))).scalar_one_or_none()
        created = p.created_at if p.created_at.tzinfo else p.created_at.replace(tzinfo=timezone.utc)
        if p.gateway_val_id:
            try:
                await verify_and_complete_payment(db, transaction_id=p.transaction_id, val_id=p.gateway_val_id)
                reconciled_succeeded += 1
                details.append({"transaction_id": p.transaction_id, "outcome": "SUCCEEDED"})
                continue
            except Exception:
                pass
        if created < cutoff or (res and res.status in (ReservationStatus.EXPIRED.value, ReservationStatus.CANCELLED.value)):
            p.status = PaymentStatus.FAILED.value
            marked_failed += 1
            details.append({"transaction_id": p.transaction_id, "outcome": "FAILED"})

    await record_audit(
        db,
        action="PAYMENTS_RECONCILED",
        resource_type="payment",
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        details={"checked": len(pending_rows), "succeeded": reconciled_succeeded, "failed": marked_failed},
    )
    await db.commit()
    return {
        "checked_count": len(pending_rows),
        "reconciled_succeeded": reconciled_succeeded,
        "marked_failed": marked_failed,
        "details": details,
    }


async def decide_refund(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    approver_user_id: uuid.UUID,
    refund_id: uuid.UUID,
    approve: bool,
    gateway_refund_ref: str | None = None,
) -> Refund:
    refund = (
        await db.execute(
            select(Refund).where(Refund.id == refund_id, Refund.organization_id == organization_id).with_for_update()
        )
    ).scalar_one_or_none()
    if not refund:
        raise NotFoundException("Refund request not found")
    if refund.status != RefundStatus.REQUESTED.value:
        raise ConflictException(f"Refund already processed ({refund.status})")

    now = datetime.now(timezone.utc)
    refund.approved_by_user_id = approver_user_id
    refund.processed_at = now

    if not approve:
        refund.status = RefundStatus.REJECTED.value
        await db.commit()
        await db.refresh(refund)
        return refund

    payment = (await db.execute(select(Payment).where(Payment.id == refund.payment_id))).scalar_one()
    adapter = SSLCommerzAdapter()
    gw_res = await adapter.initiate_refund(
        bank_tran_id=payment.gateway_val_id or payment.transaction_id,
        refund_amount=refund.amount,
        refund_remarks=refund.reason,
    )
    refund.status = RefundStatus.COMPLETED.value
    refund.gateway_refund_ref = gateway_refund_ref or gw_res.get("refund_ref_id")
    payment.status = (
        PaymentStatus.REFUNDED.value
        if refund.amount >= payment.amount
        else PaymentStatus.PARTIALLY_REFUNDED.value
    )
    await record_audit(
        db,
        action="REFUND_APPROVED",
        resource_type="refund",
        resource_id=str(refund.id),
        organization_id=organization_id,
        actor_user_id=approver_user_id,
        details={"amount": str(refund.amount)},
    )
    await db.commit()
    await db.refresh(refund)
    return refund


async def handle_gateway_callback(
    db: AsyncSession,
    *,
    transaction_id: str,
    status: str,
    val_id: str | None = None,
) -> dict:
    """Process gateway callback server-side; never trust client success without gateway verification."""
    if status == "success":
        if not val_id:
            raise BadRequestException("Missing val_id for server-side payment verification")
        return await verify_and_complete_payment(db, transaction_id=transaction_id, val_id=val_id)

    payment = (
        await db.execute(select(Payment).where(Payment.transaction_id == transaction_id).with_for_update())
    ).scalar_one_or_none()
    if not payment:
        raise NotFoundException("Payment transaction not found")

    if payment.status == PaymentStatus.SUCCEEDED.value:
        return {"payment": payment, "qr_payload": None, "already_processed": True}

    new_pay_status = PaymentStatus.FAILED.value if status == "fail" else PaymentStatus.CANCELLED.value
    payment.status = new_pay_status

    res = (
        await db.execute(select(Reservation).where(Reservation.id == payment.reservation_id).with_for_update())
    ).scalar_one_or_none()
    if res and res.status in (ReservationStatus.HELD.value, ReservationStatus.PAYMENT_PENDING.value):
        res.status = ReservationStatus.CANCELLED.value

    await record_audit(
        db,
        action=f"PAYMENT_{new_pay_status}",
        resource_type="payment",
        resource_id=str(payment.id),
        organization_id=payment.organization_id,
        details={"transaction_id": transaction_id, "callback_status": status},
    )
    await db.commit()
    await db.refresh(payment)
    return {"payment": payment, "qr_payload": None, "already_processed": False}


async def reconcile_pending_payments(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    actor_user_id: uuid.UUID,
) -> dict:
    """Reconcile pending/initiated payments against gateway or expired reservations."""
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(minutes=30)
    pending_rows = (
        await db.execute(
            select(Payment).where(
                Payment.organization_id == organization_id,
                Payment.status.in_([PaymentStatus.INITIATED.value, PaymentStatus.PENDING.value]),
            )
        )
    ).scalars().all()

    reconciled_succeeded = 0
    marked_failed = 0
    details: list[dict] = []

    for p in pending_rows:
        res = (await db.execute(select(Reservation).where(Reservation.id == p.reservation_id))).scalar_one_or_none()
        created = p.created_at if p.created_at.tzinfo else p.created_at.replace(tzinfo=timezone.utc)
        if p.gateway_val_id:
            try:
                await verify_and_complete_payment(db, transaction_id=p.transaction_id, val_id=p.gateway_val_id)
                reconciled_succeeded += 1
                details.append({"transaction_id": p.transaction_id, "outcome": "SUCCEEDED"})
                continue
            except Exception:
                pass
        if created < cutoff or (res and res.status in (ReservationStatus.EXPIRED.value, ReservationStatus.CANCELLED.value)):
            p.status = PaymentStatus.FAILED.value
            marked_failed += 1
            details.append({"transaction_id": p.transaction_id, "outcome": "FAILED"})

    await record_audit(
        db,
        action="PAYMENTS_RECONCILED",
        resource_type="payment",
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        details={"checked": len(pending_rows), "succeeded": reconciled_succeeded, "failed": marked_failed},
    )
    await db.commit()
    return {
        "checked_count": len(pending_rows),
        "reconciled_succeeded": reconciled_succeeded,
        "marked_failed": marked_failed,
        "details": details,
    }
