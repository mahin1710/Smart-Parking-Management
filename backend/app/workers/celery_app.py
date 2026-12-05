from celery import Celery
from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "parkflow",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    beat_schedule={
        "expire-stale-holds-every-minute": {
            "task": "app.workers.tasks.expire_holds_task",
            "schedule": 60.0,
        },
        "mark-no-shows-every-5-minutes": {
            "task": "app.workers.tasks.mark_no_shows_task",
            "schedule": 300.0,
        },
    },
)
