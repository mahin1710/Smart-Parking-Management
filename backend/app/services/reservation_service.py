import secrets
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from sqlalchemy import and_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestException, ConflictException, NotFoundException
from app.core.security import (
    extract_raw_qr_token,
    generate_secure_token,
    hash_token,
    sign_qr_token,
    verify_qr_signature,
)
from app.core.websocket import publish_realtime_event
from app.models.enums import (
    BookingType,
    GateAction,
    OccupancyStatus,
    PaymentStatus,
    QRTicketStatus,
    ReservationStatus,
)
from app.models.hardware import Notification
from app.models.organization import Organization
from app.models.parking import ParkingLocation, ParkingSlot
from app.models.payment import Payment
from app.models.reservation import GateAccessLog, QRTicket, Reservation, Vehicle
from app.services.audit_service import record_audit
from app.services.pricing_service import calculate_booking_quote, calculate_overstay_fee

ACTIVE_BOOKING_STATUSES = [
    ReservationStatus.HELD.value,
    ReservationStatus.PAYMENT_PENDING.value,
    ReservationStatus.RESERVED.value,
    ReservationStatus.OCCUPIED.value,
]


def _make_booking_ref() -> str:
    return f"PF-{secrets.token_hex(4).upper()}"


async def create_slot_hold(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    customer_id: uuid.UUID,
    location_id: uuid.UUID,
    slot_id: uuid.UUID,
    vehicle_id: uuid.UUID | None,
    start_time: datetime,
    end_time: datetime,
    idempotency_key: str | None = None,
    notes: str | None = None,
) -> Reservation:
    start_utc = start_time if start_time.tzinfo else start_time.replace(tzinfo=timezone.utc)
    end_utc = end_time if end_time.tzinfo else end_time.replace(tzinfo=timezone.utc)

    if end_utc <= start_utc:
        raise BadRequestException("end_time must be after start_time")

    if idempotency_key:
        existing_idem = (
            await db.execute(
                select(Reservation).where(
                    Reservation.organization_id == organization_id,
                    Reservation.customer_id == customer_id,
                    Reservation.idempotency_key == idempotency_key,
                )
            )
        ).scalar_one_or_none()
        if existing_idem:
            return existing_idem

    loc = (
        await db.execute(
            select(ParkingLocation).where(
                ParkingLocation.id == location_id,
                ParkingLocation.organization_id == organization_id,
            )
        )
    ).scalar_one_or_none()
    if not loc or not loc.is_active:
        raise ConflictException("Parking location is not active or available")

    # Pessimistic row-level lock on slot to prevent concurrent double booking
    slot = (
        await db.execute(
            select(ParkingSlot)
            .where(
                ParkingSlot.id == slot_id,
                ParkingSlot.location_id == location_id,
                ParkingSlot.organization_id == organization_id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()

    if not slot or not slot.is_active:
        raise NotFoundException("Parking slot not found or inactive")
    if slot.occupancy_status == OccupancyStatus.MAINTENANCE.value:
        raise ConflictException("Slot is under maintenance")

    # Expire any stale holds on this slot before checking overlap
    now = datetime.now(timezone.utc)
    await db.execute(
        update(Reservation)
        .where(
            Reservation.slot_id == slot_id,
            Reservation.status == ReservationStatus.HELD.value,
            Reservation.hold_expires_at < now,
        )
        .values(status=ReservationStatus.EXPIRED.value)
    )

    overlap = (
        await db.execute(
            select(Reservation).where(
                and_(
                    Reservation.slot_id == slot_id,
                    Reservation.status.in_(ACTIVE_BOOKING_STATUSES),
                    Reservation.start_time < end_utc,
                    Reservation.end_time > start_utc,
                )
            )
        )
    ).scalar_one_or_none()

    if overlap:
        raise ConflictException("Slot is already held or reserved for the requested time window")

    org = (await db.execute(select(Organization).where(Organization.id == organization_id))).scalar_one()
    _, estimated_amount, _ = await calculate_booking_quote(db, organization_id, slot, start_utc, end_utc)

    res = Reservation(
        organization_id=organization_id,
        location_id=location_id,
        slot_id=slot_id,
        customer_id=customer_id,
        vehicle_id=vehicle_id,
        booking_reference=_make_booking_ref(),
        booking_type=BookingType.ONLINE.value,
        status=ReservationStatus.HELD.value,
        start_time=start_utc,
        end_time=end_utc,
        hold_expires_at=now + timedelta(minutes=org.hold_ttl_minutes),
        estimated_amount=estimated_amount,
        final_amount=estimated_amount,
        currency=org.currency,
        idempotency_key=idempotency_key,
        notes=notes,
    )
    db.add(res)
    await db.flush()
    db.add(
        Notification(
            organization_id=organization_id,
            user_id=customer_id,
            title="Parking Slot Held",
            message=f"Slot {slot.slot_number} held ({res.booking_reference}). Complete payment before hold expires.",
            category="RESERVATION",
            metadata_json={"reservation_id": str(res.id), "booking_reference": res.booking_reference},
        )
    )
    await db.commit()
    await db.refresh(res)

    await publish_realtime_event(
        organization_id,
        "RESERVATION_HELD",
        {"reservation_id": str(res.id), "slot_id": str(slot_id), "location_id": str(location_id)},
    )
    return res


async def issue_qr_ticket_for_reservation(
    db: AsyncSession,
    reservation: Reservation,
) -> tuple[QRTicket, str]:
    raw_token = generate_secure_token(24)
    signed_payload = sign_qr_token(raw_token, reservation.organization_id, reservation.id)
    ticket = QRTicket(
        organization_id=reservation.organization_id,
        reservation_id=reservation.id,
        token_hash=hash_token(raw_token),
        token_prefix=raw_token[:8],
        status=QRTicketStatus.ACTIVE.value,
        valid_from=reservation.start_time - timedelta(minutes=30),
        valid_until=reservation.end_time + timedelta(minutes=60),
    )
    db.add(ticket)
    await db.flush()
    return ticket, signed_payload


async def create_walk_in_reservation(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    operator_user_id: uuid.UUID,
    location_id: uuid.UUID,
    slot_id: uuid.UUID,
    license_plate: str,
    vehicle_type: str,
    estimated_hours: int,
) -> tuple[Reservation, str]:
    now = datetime.now(timezone.utc)
    end_time = now + timedelta(hours=estimated_hours)

    slot = (
        await db.execute(
            select(ParkingSlot)
            .where(
                ParkingSlot.id == slot_id,
                ParkingSlot.location_id == location_id,
                ParkingSlot.organization_id == organization_id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if not slot or not slot.is_active:
        raise NotFoundException("Slot not found or inactive")
    if slot.occupancy_status != OccupancyStatus.VACANT.value:
        raise ConflictException("Slot is not vacant for walk-in")

    overlap = (
        await db.execute(
            select(Reservation).where(
                and_(
                    Reservation.slot_id == slot_id,
                    Reservation.status.in_(ACTIVE_BOOKING_STATUSES),
                    Reservation.start_time < end_time,
                    Reservation.end_time > now,
                )
            )
        )
    ).scalar_one_or_none()
    if overlap:
        raise ConflictException("Slot has an active overlapping reservation")

    vehicle = Vehicle(
        organization_id=organization_id,
        license_plate=license_plate.upper().strip(),
        vehicle_type=vehicle_type,
    )
    db.add(vehicle)
    await db.flush()

    _, estimated_amount, _ = await calculate_booking_quote(db, organization_id, slot, now, end_time)

    res = Reservation(
        organization_id=organization_id,
        location_id=location_id,
        slot_id=slot_id,
        vehicle_id=vehicle.id,
        booking_reference=_make_booking_ref(),
        booking_type=BookingType.WALK_IN.value,
        status=ReservationStatus.OCCUPIED.value,
        start_time=now,
        end_time=end_time,
        actual_entry_at=now,
        estimated_amount=estimated_amount,
        final_amount=estimated_amount,
    )
    db.add(res)
    await db.flush()

    slot.occupancy_status = OccupancyStatus.OCCUPIED.value
    ticket, signed_qr = await issue_qr_ticket_for_reservation(db, res)
    ticket.status = QRTicketStatus.USED_ENTRY.value
    ticket.entered_at = now

    db.add(
        GateAccessLog(
            organization_id=organization_id,
            location_id=location_id,
            reservation_id=res.id,
            qr_ticket_id=ticket.id,
            operator_user_id=operator_user_id,
            action=GateAction.ENTRY_GRANTED.value,
            reason="Walk-in vehicle entry",
            license_plate=vehicle.license_plate,
        )
    )
    await db.commit()
    await db.refresh(res)

    await publish_realtime_event(
        organization_id,
        "GATE_ENTRY",
        {"reservation_id": str(res.id), "slot_id": str(slot_id), "location_id": str(location_id)},
    )
    return res, signed_qr


async def verify_qr_entry(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    location_id: uuid.UUID,
    qr_payload: str,
    operator_user_id: uuid.UUID | None = None,
    device_id: uuid.UUID | None = None,
    license_plate: str | None = None,
) -> dict:
    raw_token = extract_raw_qr_token(qr_payload)
    token_h = hash_token(raw_token)
    now = datetime.now(timezone.utc)

    ticket = (
        await db.execute(
            select(QRTicket)
            .where(QRTicket.token_hash == token_h, QRTicket.organization_id == organization_id)
            .with_for_update()
        )
    ).scalar_one_or_none()

    if not ticket:
        db.add(
            GateAccessLog(
                organization_id=organization_id,
                location_id=location_id,
                device_id=device_id,
                operator_user_id=operator_user_id,
                action=GateAction.ENTRY_DENIED.value,
                reason="Invalid QR ticket",
                license_plate=license_plate,
            )
        )
        await db.commit()
        return {"granted": False, "action": GateAction.ENTRY_DENIED.value, "message": "Invalid QR ticket"}

    res = (
        await db.execute(
            select(Reservation).where(Reservation.id == ticket.reservation_id).with_for_update()
        )
    ).scalar_one()

    if not verify_qr_signature(qr_payload, organization_id, res.id):
        db.add(
            GateAccessLog(
                organization_id=organization_id,
                location_id=location_id,
                reservation_id=res.id,
                qr_ticket_id=ticket.id,
                device_id=device_id,
                operator_user_id=operator_user_id,
                action=GateAction.ENTRY_DENIED.value,
                reason="Invalid QR HMAC signature",
                license_plate=license_plate,
            )
        )
        await db.commit()
        return {"granted": False, "action": GateAction.ENTRY_DENIED.value, "message": "Invalid QR signature"}

    if res.location_id != location_id:
        db.add(
            GateAccessLog(
                organization_id=organization_id,
                location_id=location_id,
                reservation_id=res.id,
                qr_ticket_id=ticket.id,
                device_id=device_id,
                operator_user_id=operator_user_id,
                action=GateAction.ENTRY_DENIED.value,
                reason="QR ticket belongs to a different location",
                license_plate=license_plate,
            )
        )
        await db.commit()
        return {"granted": False, "action": GateAction.ENTRY_DENIED.value, "message": "Wrong parking location"}

    if ticket.status != QRTicketStatus.ACTIVE.value or res.status != ReservationStatus.RESERVED.value:
        reason = f"Ticket replay or invalid state (ticket={ticket.status}, booking={res.status})"
        db.add(
            GateAccessLog(
                organization_id=organization_id,
                location_id=location_id,
                reservation_id=res.id,
                qr_ticket_id=ticket.id,
                device_id=device_id,
                operator_user_id=operator_user_id,
                action=GateAction.ENTRY_DENIED.value,
                reason=reason,
                license_plate=license_plate,
            )
        )
        await db.commit()
        return {"granted": False, "action": GateAction.ENTRY_DENIED.value, "message": reason}

    valid_from = ticket.valid_from if ticket.valid_from.tzinfo else ticket.valid_from.replace(tzinfo=timezone.utc)
    valid_until = ticket.valid_until if ticket.valid_until.tzinfo else ticket.valid_until.replace(tzinfo=timezone.utc)
    if now < valid_from or now > valid_until:
        db.add(
            GateAccessLog(
                organization_id=organization_id,
                location_id=location_id,
                reservation_id=res.id,
                qr_ticket_id=ticket.id,
                device_id=device_id,
                operator_user_id=operator_user_id,
                action=GateAction.ENTRY_DENIED.value,
                reason="QR ticket outside validity window",
                license_plate=license_plate,
            )
        )
        await db.commit()
        return {"granted": False, "action": GateAction.ENTRY_DENIED.value, "message": "QR ticket expired or not yet valid"}

    upd = await db.execute(
        update(QRTicket)
        .where(QRTicket.id == ticket.id, QRTicket.status == QRTicketStatus.ACTIVE.value)
        .values(status=QRTicketStatus.USED_ENTRY.value, entered_at=now)
    )
    if (upd.rowcount or 0) == 0:
        db.add(
            GateAccessLog(
                organization_id=organization_id,
                location_id=location_id,
                reservation_id=res.id,
                qr_ticket_id=ticket.id,
                device_id=device_id,
                operator_user_id=operator_user_id,
                action=GateAction.ENTRY_DENIED.value,
                reason="Concurrent duplicate QR scan",
                license_plate=license_plate,
            )
        )
        await db.commit()
        return {"granted": False, "action": GateAction.ENTRY_DENIED.value, "message": "QR ticket already used"}

    res.status = ReservationStatus.OCCUPIED.value
    res.actual_entry_at = now

    slot = (await db.execute(select(ParkingSlot).where(ParkingSlot.id == res.slot_id).with_for_update())).scalar_one()
    slot.occupancy_status = OccupancyStatus.OCCUPIED.value
    veh_plate = license_plate
    if not veh_plate and res.vehicle_id:
        veh = (await db.execute(select(Vehicle).where(Vehicle.id == res.vehicle_id))).scalar_one_or_none()
        veh_plate = veh.license_plate if veh else None

    db.add(
        GateAccessLog(
            organization_id=organization_id,
            location_id=location_id,
            reservation_id=res.id,
            qr_ticket_id=ticket.id,
            device_id=device_id,
            operator_user_id=operator_user_id,
            action=GateAction.ENTRY_GRANTED.value,
            reason="Valid QR entry",
            license_plate=veh_plate,
        )
    )
    await db.commit()

    await publish_realtime_event(
        organization_id,
        "GATE_ENTRY",
        {"reservation_id": str(res.id), "slot_id": str(res.slot_id), "location_id": str(location_id)},
    )
    return {
        "granted": True,
        "action": GateAction.ENTRY_GRANTED.value,
        "message": "Entry granted. Barrier opening.",
        "reservation_id": res.id,
        "booking_reference": res.booking_reference,
        "slot_id": res.slot_id,
        "slot_number": slot.slot_number,
        "vehicle_plate": veh_plate,
        "overstay_amount": Decimal("0.00"),
    }


async def verify_qr_exit(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    location_id: uuid.UUID,
    qr_payload: str,
    operator_user_id: uuid.UUID | None = None,
    device_id: uuid.UUID | None = None,
    license_plate: str | None = None,
    confirm_overstay_payment: bool = False,
    overstay_payment_method: str = "CASH",
    confirm_slot_clear: bool = True,
) -> dict:
    raw_token = extract_raw_qr_token(qr_payload)
    token_h = hash_token(raw_token)
    now = datetime.now(timezone.utc)

    ticket = (
        await db.execute(
            select(QRTicket)
            .where(QRTicket.token_hash == token_h, QRTicket.organization_id == organization_id)
            .with_for_update()
        )
    ).scalar_one_or_none()

    if not ticket or ticket.status != QRTicketStatus.USED_ENTRY.value:
        db.add(
            GateAccessLog(
                organization_id=organization_id,
                location_id=location_id,
                qr_ticket_id=ticket.id if ticket else None,
                device_id=device_id,
                operator_user_id=operator_user_id,
                action=GateAction.EXIT_DENIED.value,
                reason="Ticket not in active occupied state",
                license_plate=license_plate,
            )
        )
        await db.commit()
        return {"granted": False, "action": GateAction.EXIT_DENIED.value, "message": "Invalid exit ticket state"}

    res = (
        await db.execute(select(Reservation).where(Reservation.id == ticket.reservation_id).with_for_update())
    ).scalar_one()

    if not verify_qr_signature(qr_payload, organization_id, res.id):
        db.add(
            GateAccessLog(
                organization_id=organization_id,
                location_id=location_id,
                reservation_id=res.id,
                qr_ticket_id=ticket.id,
                device_id=device_id,
                operator_user_id=operator_user_id,
                action=GateAction.EXIT_DENIED.value,
                reason="Invalid QR HMAC signature",
                license_plate=license_plate,
            )
        )
        await db.commit()
        return {"granted": False, "action": GateAction.EXIT_DENIED.value, "message": "Invalid QR signature"}

    slot = (await db.execute(select(ParkingSlot).where(ParkingSlot.id == res.slot_id).with_for_update())).scalar_one()
    org = (await db.execute(select(Organization).where(Organization.id == organization_id))).scalar_one()
    veh_plate = license_plate
    if not veh_plate and res.vehicle_id:
        veh = (await db.execute(select(Vehicle).where(Vehicle.id == res.vehicle_id))).scalar_one_or_none()
        veh_plate = veh.license_plate if veh else None

    overstay = await calculate_overstay_fee(db, organization_id, slot, res.end_time, now, org.grace_period_minutes)

    if overstay > Decimal("0.00") and not confirm_overstay_payment:
        db.add(
            GateAccessLog(
                organization_id=organization_id,
                location_id=location_id,
                reservation_id=res.id,
                qr_ticket_id=ticket.id,
                device_id=device_id,
                operator_user_id=operator_user_id,
                action=GateAction.EXIT_DENIED.value,
                reason=f"Overstay payment required ({org.currency} {overstay})",
                license_plate=veh_plate,
            )
        )
        await db.commit()
        return {
            "granted": False,
            "action": "PAYMENT_REQUIRED",
            "message": f"Overstay charge of {org.currency} {overstay} required before exit.",
            "reservation_id": res.id,
            "booking_reference": res.booking_reference,
            "slot_id": res.slot_id,
            "slot_number": slot.slot_number,
            "vehicle_plate": veh_plate,
            "overstay_amount": overstay,
            "payment_required": True,
            "overstay_settled": False,
        }

    if overstay > Decimal("0.00") and confirm_overstay_payment:
        db.add(
            Payment(
                organization_id=organization_id,
                reservation_id=res.id,
                idempotency_key=f"overstay-{res.id}-{secrets.token_hex(4)}",
                gateway=overstay_payment_method,
                transaction_id=f"PF-OVS-{secrets.token_hex(5).upper()}",
                amount=overstay,
                currency=org.currency,
                status=PaymentStatus.SUCCEEDED.value,
                verified_at=now,
                raw_response_json={"type": "OVERSTAY_EXIT_SETTLEMENT", "method": overstay_payment_method},
            )
        )

    ticket.status = QRTicketStatus.USED_EXIT.value
    ticket.exited_at = now
    res.status = ReservationStatus.COMPLETED.value
    res.actual_exit_at = now
    res.overstay_amount = overstay
    res.final_amount = res.estimated_amount + overstay
    if confirm_slot_clear:
        slot.occupancy_status = OccupancyStatus.VACANT.value

    db.add(
        GateAccessLog(
            organization_id=organization_id,
            location_id=location_id,
            reservation_id=res.id,
            qr_ticket_id=ticket.id,
            device_id=device_id,
            operator_user_id=operator_user_id,
            action=GateAction.EXIT_GRANTED.value,
            reason=f"Exit granted (overstay={overstay})",
            license_plate=veh_plate,
        )
    )
    await db.commit()

    await publish_realtime_event(
        organization_id,
        "GATE_EXIT",
        {
            "reservation_id": str(res.id),
            "slot_id": str(res.slot_id),
            "location_id": str(location_id),
            "overstay_amount": str(overstay),
        },
    )
    return {
        "granted": True,
        "action": GateAction.EXIT_GRANTED.value,
        "message": "Exit granted. Thank you for parking with PARKFLOW.",
        "reservation_id": res.id,
        "booking_reference": res.booking_reference,
        "slot_id": res.slot_id,
        "slot_number": slot.slot_number,
        "vehicle_plate": veh_plate,
        "overstay_amount": overstay,
        "payment_required": False,
        "overstay_settled": overstay > Decimal("0.00"),
    }


async def expire_stale_holds(db: AsyncSession) -> int:
    now = datetime.now(timezone.utc)
    result = await db.execute(
        update(Reservation)
        .where(
            Reservation.status.in_([ReservationStatus.HELD.value, ReservationStatus.PAYMENT_PENDING.value]),
            Reservation.hold_expires_at.is_not(None),
            Reservation.hold_expires_at < now,
        )
        .values(status=ReservationStatus.EXPIRED.value)
    )
    await db.commit()
    return result.rowcount or 0
