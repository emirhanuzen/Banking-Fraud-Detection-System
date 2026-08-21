"""Sahtecilik uyarisi (FraudAlert) endpoint tanimlari."""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.dependencies import ComplianceUser, CurrentUser, FraudTeamUser
from app.db.database import get_db
from app.models.enums import AlertSeverity, AlertStatus, AlertType
from app.schemas.fraud_alert import AnalysisResponse, FraudAlertResponse, FraudAlertUpdate
from app.services import fraud_service, transaction_service

router = APIRouter(prefix="/alerts", tags=["fraud-alerts"])


@router.get("", response_model=list[FraudAlertResponse])
def list_alerts(
    current_user: CurrentUser,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    account_id: int | None = Query(None, gt=0),
    alert_type: AlertType | None = Query(None, alias="type"),
    severity: AlertSeverity | None = Query(None),
    alert_status: AlertStatus | None = Query(None, alias="status"),
    db: Session = Depends(get_db),
) -> list[FraudAlertResponse]:
    """Uyarilari listeler; hesaba, ture, onem derecesine ve duruma gore filtreler."""
    return fraud_service.list_alerts(
        db,
        skip=skip,
        limit=limit,
        account_id=account_id,
        alert_type=alert_type,
        severity=severity,
        alert_status=alert_status,
    )


@router.post(
    "/analyze/{transaction_id}",
    response_model=AnalysisResponse,
    summary="Islemi kural motorundan gecir",
)
def analyze_transaction(
    transaction_id: int, current_user: FraudTeamUser, db: Session = Depends(get_db)
) -> AnalysisResponse:
    """Bir islemi elle yeniden analiz eder ve olusan uyarilari doner.

    Normal akista analiz worker tarafindan otomatik yapilir; bu endpoint
    analistlerin gecmis bir islemi tekrar degerlendirmesi icindir.
    """
    transaction = transaction_service.get_transaction(db, transaction_id)
    if transaction is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Islem bulunamadi.")

    alerts, frozen = fraud_service.analyze_transaction(db, transaction)
    return AnalysisResponse(
        transaction_id=transaction.id,
        account_id=transaction.account_id,
        alert_count=len(alerts),
        alerts=alerts,
        account_frozen=frozen,
    )


@router.get("/{alert_id}", response_model=FraudAlertResponse)
def get_alert(
    alert_id: int, current_user: CurrentUser, db: Session = Depends(get_db)
) -> FraudAlertResponse:
    alert = fraud_service.get_alert(db, alert_id)
    if alert is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Uyari bulunamadi.")
    return alert


@router.patch("/{alert_id}", response_model=FraudAlertResponse)
def update_alert(
    alert_id: int,
    payload: FraudAlertUpdate,
    current_user: ComplianceUser,
    db: Session = Depends(get_db),
) -> FraudAlertResponse:
    """Uyarinin inceleme durumunu gunceller (incelemede/kapatildi/yanlis_alarm)."""
    alert = fraud_service.get_alert(db, alert_id)
    if alert is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Uyari bulunamadi.")
    # Uyariyi kimin kapattigi token'daki kullanici adindan yazilir.
    return fraud_service.update_alert(db, alert, payload, resolved_by=current_user.username)
