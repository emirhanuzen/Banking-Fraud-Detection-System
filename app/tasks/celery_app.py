"""Celery uygulamasi - mesaj brokeri olarak RabbitMQ kullanilir.

Worker'i baslatmak icin:
    celery -A app.tasks.celery_app:celery_app worker --loglevel=info
"""
from celery import Celery

from app.core.config import settings

celery_app = Celery(
    "fraud_detection",
    broker=settings.broker_url,
    backend=settings.result_backend,
    include=["app.tasks.transaction_tasks", "app.tasks.fraud_tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="Europe/Istanbul",
    enable_utc=True,
    # Gorev "STARTED" durumunu da bildirsin ki ilerleme sorgulanabilsin
    task_track_started=True,
    result_expires=60 * 60 * 24,
    # Uzun suren toplu yuklemelerde bir worker'in kuyrugu doldurmasini onler
    worker_prefetch_multiplier=1,
    task_acks_late=True,
    # Broker acilista hazir degilse worker beklesin (Celery 6 varsayilani olacak).
    broker_connection_retry_on_startup=True,
)
