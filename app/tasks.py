# app/tasks.py
from datetime import datetime, timedelta
import redis, os
from .celery_worker import celery_app
from .email_service import send_email_smtp

redis_client = redis.from_url(os.getenv("REDIS_URL", "redis://localhost:9500/0"))

@celery_app.task(name="app.tasks.send_email_task")
def send_email_task(to_email, subject, body):
    send_email_smtp(to_email, subject, body)
    return f"✅ Email sent to {to_email}"

@celery_app.task(name="app.tasks.mark_ignored_emails")
def mark_ignored_emails():
    """Check for emails not read after 24h and mark as ignored."""
    cutoff = datetime.utcnow() - timedelta(hours=24)
    for key in redis_client.scan_iter("email:*"):
        data = redis_client.hgetall(key)
        if data.get(b"status") == b"sent":
            sent_at = datetime.fromisoformat(data[b"sent_at"].decode())
            if sent_at < cutoff:
                redis_client.hset(key, "status", "ignored")
