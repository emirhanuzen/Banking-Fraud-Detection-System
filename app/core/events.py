"""RabbitMQ uzerinden olay yayini.

Uyarilar veritabanina yazildiktan sonra "fraud.alert.created" olayi topic
exchange'e basilir; ilgilenen servisler (bildirim, raporlama vb.) kendi
kuyruklarini baglayarak dinleyebilir.

Olay yayini uygulamanin ana isini bloklamaz: broker'a ulasilamazsa hata
loglanir ama islem/uyari kaydi geri alinmaz.
"""
import logging
from datetime import datetime, timezone
from typing import Any

from kombu import Connection, Exchange, Queue
from kombu.pools import producers

from app.core.config import settings

logger = logging.getLogger(__name__)

FRAUD_EXCHANGE = Exchange("fraud_events", type="topic", durable=True)
ALERT_CREATED_EVENT = "fraud.alert.created"

# Dinleyici yokken bile olaylar kaybolmasin diye kalici bir kuyruk baglanir.
ALERT_QUEUE = Queue("fraud.alerts", exchange=FRAUD_EXCHANGE, routing_key="fraud.alert.*", durable=True)

_connection = Connection(settings.broker_url, connect_timeout=5)

_RETRY_POLICY = {"max_retries": 3, "interval_start": 0.2, "interval_step": 0.4, "interval_max": 2}


def publish_event(routing_key: str, data: dict[str, Any]) -> bool:
    """Olayi yayinlar; basarisiz olursa False doner (istisna firlatmaz)."""
    message = {
        "event": routing_key,
        "published_at": datetime.now(timezone.utc).isoformat(),
        "data": data,
    }
    try:
        with producers[_connection].acquire(block=True, timeout=5) as producer:
            producer.publish(
                message,
                exchange=FRAUD_EXCHANGE,
                routing_key=routing_key,
                declare=[FRAUD_EXCHANGE, ALERT_QUEUE],
                serializer="json",
                retry=True,
                retry_policy=_RETRY_POLICY,
            )
    except Exception:  # noqa: BLE001 - broker sorunu ana akisi durdurmamali
        logger.exception("Olay yayinlanamadi: %s", routing_key)
        return False

    logger.info("Olay yayinlandi: %s", routing_key)
    return True
