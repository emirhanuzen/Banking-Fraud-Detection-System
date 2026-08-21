"""Toplu islem yukleme gorevleri.

API bu gorevleri kuyruga birakir ve hemen 202 doner; asil yazma islemi Celery
worker'inda yapilir.
"""
from pathlib import Path
from typing import Any

from celery.utils.log import get_task_logger

from app.db.database import session_scope
from app.services import bulk_import_service
from app.tasks.celery_app import celery_app
from app.tasks.fraud_tasks import analyze_transactions_task

logger = get_task_logger(__name__)


@celery_app.task(name="transactions.import_records", bind=True)
def import_transactions_task(self, records: list[dict[str, Any]]) -> dict[str, Any]:
    """JSON dizisi halinde gonderilen islemleri kaydeder."""
    logger.info("Toplu islem yuklemesi basladi: %s kayit", len(records))
    summary = bulk_import_service.ImportSummary()
    with session_scope() as db:
        created_ids = bulk_import_service.import_records(db, records, summary)
    if created_ids:
        analyze_transactions_task.delay(created_ids)
    logger.info(
        "Toplu islem yuklemesi bitti: %s kayit, %s basarili, %s hatali",
        summary.total,
        summary.created,
        summary.failed,
    )
    return summary.as_dict()


@celery_app.task(name="transactions.import_csv", bind=True)
def import_transactions_csv_task(self, file_path: str) -> dict[str, Any]:
    """Yuklenen CSV dosyasini 5000'lik parcalar halinde okuyup kaydeder."""
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(f"Yuklenen dosya bulunamadi: {file_path}")

    def on_chunk(summary: bulk_import_service.ImportSummary, created_ids: list[int]) -> None:
        logger.info("CSV ilerleme: %s satir islendi", summary.total)
        self.update_state(state="PROGRESS", meta=summary.as_dict(include_ids=False))
        # Her parca yazilir yazilmaz analize gonderilir; dosyanin bitmesi beklenmez.
        if created_ids:
            analyze_transactions_task.delay(created_ids)

    logger.info("CSV yuklemesi basladi: %s", path.name)
    with session_scope() as db:
        summary = bulk_import_service.import_csv(db, path, on_chunk=on_chunk)
    logger.info(
        "CSV yuklemesi bitti: %s satir, %s basarili, %s hatali",
        summary.total,
        summary.created,
        summary.failed,
    )
    result = summary.as_dict(include_ids=False)
    result["file"] = path.name
    return result
