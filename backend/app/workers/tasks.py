import asyncio
from datetime import datetime, timedelta, timezone
from sqlalchemy import update

from app.db.session import AsyncSessionLocal
from app.models.enums import ReservationStatus
from app.models.reservation import Reservation
from app.services.notification_service import evaluate_system_alerts, process_pending_email_notifications
from app.services.reservation_service import expire_stale_holds
from app.workers.celery_app import celery_app


@celery_app.task(name="app.workers.tasks.expire_holds_task")
def expire_holds_task() -> int:
    async def _run() -> int:
        async with AsyncSessionLocal() as db:
            return await expire_stale_holds(db)

    return asyncio.run(_run())


@celery_app.task(name="app.workers.tasks.mark_no_shows_task")
def mark_no_shows_task() -> int:
    async def _run() -> int:
        async with AsyncSessionLocal() as db:
            cutoff = datetime.now(timezone.utc) - timedelta(minutes=60)
            result = await db.execute(
                update(Reservation)
                .where(
                    Reservation.status == ReservationStatus.RESERVED.value,
                    Reservation.start_time < cutoff,
                    Reservation.actual_entry_at.is_(None),
                )
                .values(status=ReservationStatus.NO_SHOW.value)
            )
            await db.commit()
            return result.rowcount or 0

    return asyncio.run(_run())


@celery_app.task(name="app.workers.tasks.process_email_notifications_task")
def process_email_notifications_task() -> dict:
    async def _run() -> dict:
        async with AsyncSessionLocal() as db:
            return await process_pending_email_notifications(db)

    return asyncio.run(_run())


@celery_app.task(name="app.workers.tasks.check_system_alerts_task")
def check_system_alerts_task() -> dict:
    async def _run() -> dict:
        async with AsyncSessionLocal() as db:
            return await evaluate_system_alerts(db)

    return asyncio.run(_run())
