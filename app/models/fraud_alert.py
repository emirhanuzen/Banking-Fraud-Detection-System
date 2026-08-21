"""FraudAlert (sahtecilik uyarisi) ORM modeli."""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, Enum, ForeignKey, Index, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base
from app.models.enums import AlertSeverity, AlertStatus, AlertType


class FraudAlert(Base):
    __tablename__ = "fraud_alerts"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), index=True, nullable=False
    )
    # Uyariyi tetikleyen islem silinse bile uyari kaydi tarihce olarak kalir
    transaction_id: Mapped[int | None] = mapped_column(
        ForeignKey("transactions.id", ondelete="SET NULL"), index=True, nullable=True
    )
    alert_type: Mapped[AlertType] = mapped_column(
        Enum(AlertType, name="alert_type_enum"), nullable=False
    )
    severity: Mapped[AlertSeverity] = mapped_column(
        Enum(AlertSeverity, name="alert_severity_enum"), nullable=False
    )
    status: Mapped[AlertStatus] = mapped_column(
        Enum(AlertStatus, name="alert_status_enum"), nullable=False, default=AlertStatus.ACIK
    )
    description: Mapped[str] = mapped_column(String(400), nullable=False)
    # Kuralin bakti deger ve esik - uyarinin neden uretildigi sonradan denetlenebilsin
    observed_value: Mapped[Decimal | None] = mapped_column(Numeric(15, 2), nullable=True)
    threshold_value: Mapped[Decimal | None] = mapped_column(Numeric(15, 2), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_by: Mapped[str | None] = mapped_column(String(120), nullable=True)

    account = relationship("Account", back_populates="alerts")

    __table_args__ = (
        # Otomatik dondurma kontrolu hesap + onem derecesi uzerinden sayim yapar
        Index("ix_fraud_alerts_account_severity", "account_id", "severity"),
    )

    def __repr__(self) -> str:  # pragma: no cover - hata ayiklama yardimcisi
        return f"<FraudAlert #{self.id} {self.alert_type.value} ({self.severity.value})>"
