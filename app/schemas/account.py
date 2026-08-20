"""Account icin Pydantic sema tanimlari."""
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import AccountStatus, RiskLevel


class AccountBase(BaseModel):
    account_number: str = Field(..., min_length=6, max_length=32, examples=["TR330006100519"])
    owner_name: str = Field(..., min_length=2, max_length=120, examples=["Emirhan Uzen"])


class AccountCreate(AccountBase):
    balance: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=15, decimal_places=2)
    risk_level: RiskLevel = RiskLevel.DUSUK
    status: AccountStatus = AccountStatus.AKTIF


class AccountUpdate(BaseModel):
    """Kismi guncelleme - sadece gonderilen alanlar degistirilir."""

    owner_name: str | None = Field(default=None, min_length=2, max_length=120)
    balance: Decimal | None = Field(default=None, ge=0, max_digits=15, decimal_places=2)
    risk_level: RiskLevel | None = None
    status: AccountStatus | None = None


class AccountResponse(AccountBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    balance: Decimal
    risk_level: RiskLevel
    status: AccountStatus
    created_at: datetime
    updated_at: datetime
