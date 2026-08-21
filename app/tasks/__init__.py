"""Celery gorevleri."""
from app.tasks.celery_app import celery_app  # noqa: F401

__all__ = ["celery_app"]
