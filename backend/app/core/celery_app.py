"""
Celery application factory.
Broker and result backend are both Redis.
"""

from celery import Celery

from app.core.config import settings

celery_app = Celery(
    "expert_knowledge_copilot",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=[
        "app.agents.ingest_agent",
    ],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    worker_prefetch_multiplier=1,
)
