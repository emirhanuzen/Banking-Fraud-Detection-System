"""FraudAlert icin Pydantic sema tanimlari."""
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import AlertSeverity, AlertStatus, AlertType


class FraudAlertResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    account_id: int
    transaction_id: int | None
    alert_type: AlertType
    severity: AlertSeverity
    status: AlertStatus
    description: str
    observed_value: Decimal | None
    threshold_value: Decimal | None
    created_at: datetime
    resolved_at: datetime | None
    resolved_by: str | None


class FraudAlertUpdate(BaseModel):
    """Uyarinin inceleme durumunun guncellenmesi."""

    status: AlertStatus


class AnalysisResponse(BaseModel):
    """Bir islemin sahtecilik analizinin sonucu."""

    transaction_id: int
    account_id: int
    alert_count: int
    alerts: list[FraudAlertResponse] = Field(default_factory=list)
    account_frozen: bool = Field(
        ..., description="Biriken uyarilar nedeniyle hesap donduruldu mu."
    )
