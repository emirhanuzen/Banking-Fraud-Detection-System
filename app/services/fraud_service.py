"""Sahtecilik kural motoru ve uyari (FraudAlert) is mantigi.

Kurallar:
1. Anormal tutar    : hesabin gecmis ortalama tutarinin belirgin sekilde ustunde islem.
2. Hiz asimi        : kisa surede (varsayilan 5 dakika) cok sik islem.
3. Konum uyusmazligi: yakin zamanda farkli konumlardan islem.

Kurallar uyari uretirse, hesapta biriken acik yuksek/kritik uyari sayisi esigi
asiyorsa hesap otomatik olarak "donduruldu" durumuna alinir.
"""
import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.events import ALERT_CREATED_EVENT, publish_event
from app.core.exceptions import TransactionNotFoundError
from app.models.account import Account
from app.models.enums import (
    AccountStatus,
    AlertSeverity,
    AlertStatus,
    AlertType,
    RiskLevel,
)
from app.models.fraud_alert import FraudAlert
from app.models.transaction import Transaction
from app.schemas.fraud_alert import FraudAlertUpdate

logger = logging.getLogger(__name__)

# Otomatik dondurmeye sayilan onem dereceleri ve halen "acik" sayilan durumlar
HIGH_SEVERITIES = (AlertSeverity.YUKSEK, AlertSeverity.KRITIK)
OPEN_STATUSES = (AlertStatus.ACIK, AlertStatus.INCELEMEDE)

_TWO_PLACES = Decimal("0.01")


def _to_decimal(value: object) -> Decimal:
    """SQL fonksiyonlarindan donen degeri (float/Decimal) Decimal'e cevirir."""
    return value if isinstance(value, Decimal) else Decimal(str(value))


def _check_abnormal_amount(db: Session, transaction: Transaction) -> FraudAlert | None:
    """Kural 1: gecmis ortalamaya gore anormal yuksek tutar."""
    stmt = select(func.count(Transaction.id), func.avg(Transaction.amount)).where(
        Transaction.account_id == transaction.account_id,
        Transaction.id != transaction.id,
        Transaction.timestamp <= transaction.timestamp,
    )
    history_count, average = db.execute(stmt).one()

    # Ortalama az sayida islemle guvenilir olmaz; yeni hesaplarda kural islemez.
    if not history_count or history_count < settings.FRAUD_AMOUNT_MIN_HISTORY or average is None:
        return None

    average = _to_decimal(average).quantize(_TWO_PLACES)
    threshold = (average * _to_decimal(settings.FRAUD_AMOUNT_MULTIPLIER)).quantize(_TWO_PLACES)
    if transaction.amount <= threshold:
        return None

    severity = AlertSeverity.KRITIK if transaction.amount >= threshold * 2 else AlertSeverity.YUKSEK
    return FraudAlert(
        account_id=transaction.account_id,
        transaction_id=transaction.id,
        alert_type=AlertType.ANORMAL_TUTAR,
        severity=severity,
        description=(
            f"Hesabin gecmis {history_count} isleminin ortalamasi {average} iken "
            f"{transaction.amount} tutarinda islem yapildi (esik: {threshold})."
        ),
        observed_value=transaction.amount,
        threshold_value=threshold,
    )


def _check_velocity(db: Session, transaction: Transaction) -> FraudAlert | None:
    """Kural 2: kisa surede cok sik islem (velocity check)."""
    window = timedelta(minutes=settings.FRAUD_VELOCITY_WINDOW_MINUTES)
    window_start = transaction.timestamp - window

    stmt = select(func.count(Transaction.id)).where(
        Transaction.account_id == transaction.account_id,
        Transaction.timestamp >= window_start,
        Transaction.timestamp <= transaction.timestamp,
    )
    recent_count = db.execute(stmt).scalar_one()
    limit = settings.FRAUD_VELOCITY_MAX_COUNT
    if recent_count <= limit:
        return None

    severity = AlertSeverity.KRITIK if recent_count >= limit * 2 else AlertSeverity.YUKSEK
    return FraudAlert(
        account_id=transaction.account_id,
        transaction_id=transaction.id,
        alert_type=AlertType.HIZ_ASIMI,
        severity=severity,
        description=(
            f"Son {settings.FRAUD_VELOCITY_WINDOW_MINUTES} dakikada {recent_count} islem "
            f"yapildi (izin verilen: {limit})."
        ),
        observed_value=Decimal(recent_count),
        threshold_value=Decimal(limit),
    )


def _check_location(db: Session, transaction: Transaction) -> FraudAlert | None:
    """Kural 3: yakin zamanda farkli konumlardan islem."""
    if not transaction.location:
        return None

    window = timedelta(minutes=settings.FRAUD_LOCATION_WINDOW_MINUTES)
    window_start = transaction.timestamp - window

    stmt = (
        select(Transaction.location)
        .where(
            Transaction.account_id == transaction.account_id,
            Transaction.id != transaction.id,
            Transaction.timestamp >= window_start,
            Transaction.timestamp <= transaction.timestamp,
            Transaction.location.is_not(None),
            Transaction.location != transaction.location,
        )
        .group_by(Transaction.location)
        .order_by(func.max(Transaction.timestamp).desc())
        .limit(3)
    )
    others = list(db.execute(stmt).scalars().all())
    if not others:
        return None

    konumlar = ", ".join(others)
    return FraudAlert(
        account_id=transaction.account_id,
        transaction_id=transaction.id,
        alert_type=AlertType.KONUM_UYUSMAZLIGI,
        severity=AlertSeverity.YUKSEK,
        description=(
            f"Son {settings.FRAUD_LOCATION_WINDOW_MINUTES} dakika icinde farkli konumlardan "
            f"islem yapildi: {transaction.location} / {konumlar}."
        ),
        observed_value=Decimal(len(others) + 1),
        threshold_value=Decimal(1),
    )


RULES = (_check_abnormal_amount, _check_velocity, _check_location)


def _publish_alert_created(alert: FraudAlert, account_number: str) -> None:
    publish_event(
        ALERT_CREATED_EVENT,
        {
            "alert_id": alert.id,
            "account_id": alert.account_id,
            "account_number": account_number,
            "transaction_id": alert.transaction_id,
            "alert_type": alert.alert_type.value,
            "severity": alert.severity.value,
            "description": alert.description,
            "created_at": alert.created_at.isoformat() if alert.created_at else None,
        },
    )


def open_high_severity_count(db: Session, account_id: int) -> int:
    """Hesapta acik duran yuksek/kritik uyari sayisi."""
    stmt = select(func.count(FraudAlert.id)).where(
        FraudAlert.account_id == account_id,
        FraudAlert.severity.in_(HIGH_SEVERITIES),
        FraudAlert.status.in_(OPEN_STATUSES),
    )
    return db.execute(stmt).scalar_one()


def apply_auto_freeze(db: Session, account: Account) -> bool:
    """Esikten fazla acik yuksek/kritik uyarisi olan hesabi dondurur."""
    if account.status is AccountStatus.DONDURULDU:
        return False

    alert_count = open_high_severity_count(db, account.id)
    if alert_count <= settings.FRAUD_AUTO_FREEZE_THRESHOLD:
        return False

    account.status = AccountStatus.DONDURULDU
    account.risk_level = RiskLevel.YUKSEK
    db.commit()
    logger.warning(
        "Hesap otomatik donduruldu: %s (%s acik yuksek/kritik uyari)",
        account.account_number,
        alert_count,
    )
    return True


def evaluate_transaction(db: Session, transaction: Transaction) -> list[FraudAlert]:
    """Islemi tum kurallardan gecirir ve uretilen uyarilari kaydeder."""
    alerts = [alert for rule in RULES if (alert := rule(db, transaction)) is not None]
    if not alerts:
        return []

    db.add_all(alerts)
    db.commit()
    for alert in alerts:
        db.refresh(alert)

    # Olay, kayit veritabanina yazildiktan SONRA yayinlanir; dinleyici uyariyi sorgulayabilsin.
    account_number = transaction.account.account_number if transaction.account else ""
    for alert in alerts:
        _publish_alert_created(alert, account_number)

    return alerts


def analyze_transaction(
    db: Session, transaction: Transaction
) -> tuple[list[FraudAlert], bool]:
    """Islemi analiz eder; uretilen uyarilari ve hesabin donduruldugu bilgisini doner."""
    alerts = evaluate_transaction(db, transaction)
    frozen = False
    if alerts and transaction.account is not None:
        frozen = apply_auto_freeze(db, transaction.account)
    return alerts, frozen


def analyze_transaction_by_id(db: Session, transaction_id: int) -> tuple[list[FraudAlert], bool]:
    """Kimlikten islemi bulup analiz eder (Celery worker'i bu yolu kullanir)."""
    transaction = db.get(Transaction, transaction_id)
    if transaction is None:
        raise TransactionNotFoundError(transaction_id)
    return analyze_transaction(db, transaction)


def get_alert(db: Session, alert_id: int) -> FraudAlert | None:
    return db.get(FraudAlert, alert_id)


def list_alerts(
    db: Session,
    skip: int = 0,
    limit: int = 50,
    account_id: int | None = None,
    alert_type: AlertType | None = None,
    severity: AlertSeverity | None = None,
    alert_status: AlertStatus | None = None,
) -> list[FraudAlert]:
    stmt = select(FraudAlert).order_by(FraudAlert.created_at.desc(), FraudAlert.id.desc())
    if account_id is not None:
        stmt = stmt.where(FraudAlert.account_id == account_id)
    if alert_type is not None:
        stmt = stmt.where(FraudAlert.alert_type == alert_type)
    if severity is not None:
        stmt = stmt.where(FraudAlert.severity == severity)
    if alert_status is not None:
        stmt = stmt.where(FraudAlert.status == alert_status)
    stmt = stmt.offset(skip).limit(limit)
    return list(db.execute(stmt).scalars().all())


def update_alert(
    db: Session, alert: FraudAlert, payload: FraudAlertUpdate, resolved_by: str | None = None
) -> FraudAlert:
    """Uyarinin inceleme durumunu gunceller."""
    alert.status = payload.status
    if payload.status in (AlertStatus.KAPATILDI, AlertStatus.YANLIS_ALARM):
        alert.resolved_at = datetime.now(timezone.utc)
        alert.resolved_by = resolved_by
    else:
        alert.resolved_at = None
        alert.resolved_by = None
    db.commit()
    db.refresh(alert)
    return alert
