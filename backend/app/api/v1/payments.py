import uuid
from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, require_any_permission, require_permissions, require_tenant_id
from app.core.rate_limit import check_rate_limit
from app.db.session import get_db
from app.models.enums import UserRole
from app.models.payment import Payment, Refund
from app.models.reservation import Reservation
from app.schemas.payment import (
    PaymentInitiateRequest,
    PaymentInitiateResponse,
    PaymentOut,
    RefundDecisionRequest,
    RefundOut,
    RefundRequestCreate,
    SSLCommerzVerifyRequest,
)
from app.services.payment_service import (
    decide_refund,
    initiate_reservation_payment,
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
