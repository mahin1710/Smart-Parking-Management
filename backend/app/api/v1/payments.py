import uuid
from datetime import datetime, timezone
from decimal import Decimal
from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, require_any_permission, require_permissions, require_tenant_id
from app.core.exceptions import ForbiddenException, NotFoundException
from app.core.rate_limit import check_rate_limit
from app.db.session import get_db
from app.models.auth import User
from app.models.enums import PaymentStatus, RefundStatus, UserRole
from app.models.organization import Organization
from app.models.parking import ParkingLocation
from app.models.payment import Payment, Refund
from app.models.reservation import Reservation
from app.schemas.payment import (
    FinanceDashboardOut,
    GatewayBreakdownItem,
    LocationRevenueItem,
    PaymentCallbackRequest,
    PaymentInitiateRequest,
    PaymentInitiateResponse,
    PaymentOut,
    PaymentReceiptOut,
    ReconciliationOut,
    RefundDecisionRequest,
    RefundOut,
    RefundRequestCreate,
    SSLCommerzVerifyRequest,
)
from app.services.payment_service import (
    decide_refund,
    handle_gateway_callback,
    initiate_reservation_payment,
    reconcile_pending_payments,
    request_refund,
    verify_and_complete_payment,
)

router = APIRouter(prefix="/payments", tags=["Payments & Refunds"])


@router.get("", response_model=list[PaymentOut])
async def list_payments(
    ctx: AuthContext = Depends(require_any_permission("payments:read", "payments:read_own")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    stmt = select(Payment).where(Payment.organization_id == org_id)
    if ctx.role == UserRole.CUSTOMER.value:
        stmt = stmt.join(Reservation, Reservation.id == Payment.reservation_id).where(
            Reservation.customer_id == ctx.user.id
        )
    rows = (await db.execute(stmt.order_by(Payment.created_at.desc()).limit(200))).scalars().all()
    return list(rows)


@router.post("/initiate", response_model=PaymentInitiateResponse, status_code=201)
async def initiate_payment(
    payload: PaymentInitiateRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permissions("slots:read")),
    db: AsyncSession = Depends(get_db),
):
    await check_rate_limit(request, key_prefix="pay_init", max_requests=20, window_seconds=60)
    org_id = require_tenant_id(ctx)
    result = await initiate_reservation_payment(
        db,
        organization_id=org_id,
        user=ctx.user,
        reservation_id=payload.reservation_id,
        idempotency_key=payload.idempotency_key,
        gateway=payload.gateway,
    )
    return PaymentInitiateResponse(**result)


@router.post("/sslcommerz/verify")
async def verify_sslcommerz_payment(
    payload: SSLCommerzVerifyRequest,
    db: AsyncSession = Depends(get_db),
):
    result = await verify_and_complete_payment(
        db,
        transaction_id=payload.transaction_id,
        val_id=payload.val_id,
    )
    return {
        "payment": PaymentOut.model_validate(result["payment"]),
        "qr_payload": result["qr_payload"],
        "already_processed": result["already_processed"],
    }


@router.post("/sslcommerz/ipn")
async def sslcommerz_ipn(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    form = await request.form()
    tran_id = str(form.get("tran_id", ""))
    val_id = str(form.get("val_id", ""))
    result = await verify_and_complete_payment(db, transaction_id=tran_id, val_id=val_id)
    return {"status": "OK", "payment_status": result["payment"].status}


@router.get("/refunds", response_model=list[RefundOut])
async def list_refunds(
    ctx: AuthContext = Depends(require_permissions("refunds:request")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    stmt = select(Refund).where(Refund.organization_id == org_id)
    if ctx.role == UserRole.CUSTOMER.value:
        stmt = stmt.where(Refund.requested_by_user_id == ctx.user.id)
    rows = (await db.execute(stmt.order_by(Refund.created_at.desc()))).scalars().all()
    return list(rows)


@router.post("/refunds", response_model=RefundOut, status_code=201)
async def create_refund_request(
    payload: RefundRequestCreate,
    ctx: AuthContext = Depends(require_permissions("refunds:request")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    return await request_refund(
        db,
        organization_id=org_id,
        user_id=ctx.user.id,
        payment_id=payload.payment_id,
        amount=payload.amount,
        reason=payload.reason,
    )


@router.post("/refunds/{refund_id}/decide", response_model=RefundOut)
async def decide_refund_request(
    refund_id: uuid.UUID,
    payload: RefundDecisionRequest,
    ctx: AuthContext = Depends(require_permissions("refunds:approve")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    return await decide_refund(
        db,
        organization_id=org_id,
        approver_user_id=ctx.user.id,
        refund_id=refund_id,
        approve=payload.approve,
        gateway_refund_ref=payload.gateway_refund_ref,
    )


@router.post("/sslcommerz/callback")
async def sslcommerz_callback(
    payload: PaymentCallbackRequest,
    db: AsyncSession = Depends(get_db),
):
    result = await handle_gateway_callback(
        db,
        transaction_id=payload.transaction_id,
        status=payload.status,
        val_id=payload.val_id,
    )
    return {
        "payment": PaymentOut.model_validate(result["payment"]),
        "qr_payload": result["qr_payload"],
        "already_processed": result["already_processed"],
    }


@router.get("/{payment_id}/receipt", response_model=PaymentReceiptOut)
async def get_payment_receipt(
    payment_id: uuid.UUID,
    ctx: AuthContext = Depends(require_any_permission("payments:read", "payments:read_own")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    payment = (
        await db.execute(
            select(Payment).where(Payment.id == payment_id, Payment.organization_id == org_id)
        )
    ).scalar_one_or_none()
    if not payment:
        raise NotFoundException("Payment not found")

    res = (await db.execute(select(Reservation).where(Reservation.id == payment.reservation_id))).scalar_one()
    if ctx.role == UserRole.CUSTOMER.value and res.customer_id != ctx.user.id:
        raise ForbiddenException("Cannot access another customer's receipt")

    org = (await db.execute(select(Organization).where(Organization.id == org_id))).scalar_one()
    cust = (
        (await db.execute(select(User).where(User.id == res.customer_id))).scalar_one_or_none()
        if res.customer_id
        else None
    )
    return PaymentReceiptOut(
        receipt_number=f"RCP-{payment.transaction_id}",
        payment_id=payment.id,
        transaction_id=payment.transaction_id,
        booking_reference=res.booking_reference,
        organization_name=org.name,
        customer_name=cust.full_name if cust else "Walk-in Customer",
        customer_email=cust.email if cust else None,
        gateway=payment.gateway,
        amount=payment.amount,
        currency=payment.currency,
        status=payment.status,
        verified_at=payment.verified_at,
        created_at=payment.created_at,
    )


@router.post("/reconcile", response_model=ReconciliationOut)
async def reconcile_payments(
    ctx: AuthContext = Depends(require_permissions("refunds:approve")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    result = await reconcile_pending_payments(db, organization_id=org_id, actor_user_id=ctx.user.id)
    return ReconciliationOut(**result)


@router.get("/finance-dashboard", response_model=FinanceDashboardOut)
async def get_finance_dashboard(
    ctx: AuthContext = Depends(require_permissions("analytics:read")),
    db: AsyncSession = Depends(get_db),
):
    org_id = require_tenant_id(ctx)
    org = (await db.execute(select(Organization).where(Organization.id == org_id))).scalar_one()
    now = datetime.now(timezone.utc)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    payments = (await db.execute(select(Payment).where(Payment.organization_id == org_id))).scalars().all()
    refunds = (await db.execute(select(Refund).where(Refund.organization_id == org_id))).scalars().all()
    locations = {
        loc.id: loc.name
        for loc in (await db.execute(select(ParkingLocation).where(ParkingLocation.organization_id == org_id))).scalars().all()
    }
    res_locs = {
        r.id: r.location_id
        for r in (await db.execute(select(Reservation).where(Reservation.organization_id == org_id))).scalars().all()
    }

    daily_rev = Decimal("0.00")
    monthly_rev = Decimal("0.00")
    succeeded_count = 0
    failed_count = 0
    loc_totals: dict[uuid.UUID, dict] = {}
    gw_totals: dict[str, dict] = {}

    for p in payments:
        created = p.created_at if p.created_at.tzinfo else p.created_at.replace(tzinfo=timezone.utc)
        if p.status in (PaymentStatus.SUCCEEDED.value, PaymentStatus.PARTIALLY_REFUNDED.value):
            succeeded_count += 1
            if created >= today_start:
                daily_rev += p.amount
            if created >= month_start:
                monthly_rev += p.amount

            loc_id = res_locs.get(p.reservation_id)
            if loc_id:
                entry = loc_totals.setdefault(
                    loc_id,
                    {"location_id": loc_id, "location_name": locations.get(loc_id, "Unknown"), "revenue": Decimal("0.00"), "transaction_count": 0},
                )
                entry["revenue"] += p.amount
                entry["transaction_count"] += 1

            gw = gw_totals.setdefault(p.gateway, {"gateway": p.gateway, "count": 0, "amount": Decimal("0.00")})
            gw["count"] += 1
            gw["amount"] += p.amount
        elif p.status in (PaymentStatus.FAILED.value, PaymentStatus.CANCELLED.value):
            failed_count += 1

    pending_refunds = sum(1 for r in refunds if r.status == RefundStatus.REQUESTED.value)

    return FinanceDashboardOut(
        currency=org.currency,
        daily_revenue=daily_rev,
        monthly_revenue=monthly_rev,
        total_transactions=len(payments),
        successful_payments=succeeded_count,
        failed_payments=failed_count,
        pending_refunds=pending_refunds,
        location_wise_revenue=[LocationRevenueItem(**v) for v in loc_totals.values()],
        payment_method_breakdown=[GatewayBreakdownItem(**v) for v in gw_totals.values()],
    )
