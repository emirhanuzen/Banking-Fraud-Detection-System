"""Sahtecilik analizi gorevleri.

Islem kaydedildikten sonra analiz ayri bir gorev olarak kuyruga birakilir;
boylece istek/yukleme akisi kural motorunu beklemez.
"""
from typing import Any

from celery.utils.log import get_task_logger

from app.core.exceptions import TransactionNotFoundError
from app.db.database import session_scope
from app.services import fraud_service
from app.tasks.celery_app import celery_app

logger = get_task_logger(__name__)


@celery_app.task(name="fraud.analyze_transaction", bind=True, max_retries=3)
def analyze_transaction_task(self, transaction_id: int) -> dict[str, Any]:
    """Tek bir islemi kural motorundan gecirir."""
    try:
        with session_scope() as db:
            alerts, frozen = fraud_service.analyze_transaction_by_id(db, transaction_id)
            result = {
                "transaction_id": transaction_id,
                "alerts": [
                    {
                        "id": alert.id,
                        "type": alert.alert_type.value,
                        "severity": alert.severity.value,
                    }
                    for alert in alerts
                ],
                "account_frozen": frozen,
            }
    except TransactionNotFoundError as exc:
        # Islem silinmis olabilir; tekrar denemek anlamsiz.
        logger.warning("Analiz atlandi: %s", exc)
        return {"transaction_id": transaction_id, "alerts": [], "account_frozen": False}

    if result["alerts"]:
        logger.info(
            "Islem #%s icin %s uyari uretildi", transaction_id, len(result["alerts"])
        )
    return result


@celery_app.task(name="fraud.analyze_transactions", bind=True)
def analyze_transactions_task(self, transaction_ids: list[int]) -> dict[str, Any]:
    """Toplu yuklemeden gelen islemleri sirayla analiz eder."""
    alert_count = 0
    frozen_accounts = 0
    with session_scope() as db:
        for transaction_id in transaction_ids:
            try:
                alerts, frozen = fraud_service.analyze_transaction_by_id(db, transaction_id)
            except TransactionNotFoundError as exc:
                logger.warning("Analiz atlandi: %s", exc)
                continue
            alert_count += len(alerts)
            frozen_accounts += int(frozen)

    logger.info(
        "%s islem analiz edildi: %s uyari, %s hesap donduruldu",
        len(transaction_ids),
        alert_count,
        frozen_accounts,
    )
    return {
        "analyzed": len(transaction_ids),
        "alerts": alert_count,
        "frozen_accounts": frozen_accounts,
    }
