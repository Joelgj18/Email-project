from celery import Celery
import os

celery_app = Celery(
    "app",
    broker=os.getenv("REDIS_URL", "redis://redis9600:9600/0"),
    backend=os.getenv("REDIS_URL", "redis://redis9600:9600/0")
)


# 👇 ensure Celery can discover the task module
celery_app.autodiscover_tasks(["app.tasks"])

celery_app.conf.beat_schedule = {
    "mark-ignored-every-6h": {
        "task": "app.tasks.mark_ignored_emails",
        "schedule": 21600,  # every 6 hours
    },
}
