"""
Celery configuration + global TransientError type.

Phase-4 hardening: tasks now opt into automatic retries on transient
failures (network blips, provider rate-limits) with exponential
backoff + jitter, capped at 5 attempts. Tasks that hit a permanent
error should raise a non-TransientError so they fail fast and route
to the dead-letter queue (a future Phase-5 item).

Usage in a task module::

    from tasks.celery_app import celery_app, TransientError

    @celery_app.task(
        name='tasks.foo.bar',
        autoretry_for=(TransientError,),
        retry_backoff=True,
        retry_jitter=True,
        retry_kwargs={"max_retries": 5},
    )
    def bar(...): ...

    # Or rely on the shared task_default options below — every task
    # inherits autoretry_for=(TransientError,) without needing the
    # decorator kwargs.
"""
from celery import Celery
from celery.schedules import crontab

from config.settings import settings


class TransientError(Exception):
    """
    Marker exception for errors a Celery task should retry on.

    Wrap genuinely-transient failures (HTTP 5xx from an external API,
    network timeouts, Redis connection drops, Anthropic overloaded)
    in this class. Anything else propagates and fails the task.
    """


# Initialize Celery
celery_app = Celery(
    "careeros",
    broker=settings.CELERY_BROKER_URL or settings.REDIS_URL,
    backend=settings.CELERY_RESULT_BACKEND or settings.REDIS_URL,
    include=["tasks.scheduled_tasks", "tasks.agent_tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=30 * 60,
    task_soft_time_limit=25 * 60,
    # Global retry policy — every @celery_app.task inherits these
    # unless it sets them explicitly. The default Celery behavior is
    # "no retries"; we flip that to "retry on TransientError with
    # exponential backoff + jitter, capped at 5 attempts".
    task_acks_late=True,                       # ack only after successful run
    task_reject_on_worker_lost=True,           # re-queue if a worker dies mid-task
    task_default_retry_delay=10,               # initial backoff (seconds)
    task_annotations={
        "*": {
            "autoretry_for": (TransientError,),
            "retry_backoff": True,             # 10s, 20s, 40s, 80s, 160s
            "retry_backoff_max": 300,
            "retry_jitter": True,
            "max_retries": 5,
        },
    },
)

# Periodic task schedule
celery_app.conf.beat_schedule = {
    # Daily opportunity discovery (6 AM)
    "discover-opportunities-daily": {
        "task": "tasks.scheduled_tasks.discover_opportunities_task",
        "schedule": crontab(hour=6, minute=0),
    },
    # Check for follow-ups needed (every 6 hours)
    "check-followups": {
        "task": "tasks.scheduled_tasks.check_followups_task",
        "schedule": crontab(minute=0, hour="*/6"),
    },
    # Send approved messages (every hour during work hours)
    "send-approved-messages": {
        "task": "tasks.scheduled_tasks.send_approved_messages_task",
        "schedule": crontab(minute=0, hour="9-18"),
    },
    # Daily content curation (8 AM)
    "curate-daily-content": {
        "task": "tasks.scheduled_tasks.curate_content_task",
        "schedule": crontab(hour=8, minute=0),
    },
    # Weekly performance report (Sunday 7 PM)
    "weekly-report": {
        "task": "tasks.scheduled_tasks.generate_weekly_report_task",
        "schedule": crontab(day_of_week=0, hour=19, minute=0),
    },
    # Analyze responses (every 2 hours)
    "analyze-responses": {
        "task": "tasks.scheduled_tasks.analyze_responses_task",
        "schedule": crontab(minute=0, hour="*/2"),
    },
}

# Task routing
celery_app.conf.task_routes = {
    "tasks.scheduled_tasks.*": {"queue": "scheduled"},
    "tasks.agent_tasks.*": {"queue": "agents"},
}
