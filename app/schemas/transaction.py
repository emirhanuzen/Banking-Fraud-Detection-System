"""Transaction icin Pydantic sema tanimlari."""
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import TransactionStatus, TransactionType


class TransactionBase(BaseModel):
    amount: Decimal = Field(..., gt=0, max_digits=15, decimal_places=2, examples=["1500.00"])
    transaction_type: TransactionType = TransactionType.YATIRMA
    location: str | None = Field(default=None, max_length=80, examples=["Istanbul/TR"])
    ip_address: str | None = Field(default=None, max_length=45, examples=["88.230.10.4"])
    timestamp: datetime | None = Field(
        default=None, description="Bos birakilirsa sunucu zamani kullanilir."
    )


class TransactionCreate(TransactionBase):
    account_id: int = Field(..., gt=0)


class TransactionUpdate(BaseModel):
    """Islem durumunun guncellenmesi (ornegin analist onayi/reddi)."""

    status: TransactionStatus


class TransactionResponse(TransactionBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    account_id: int
    timestamp: datetime
    status: TransactionStatus
    created_at: datetime


class BulkItemError(BaseModel):
    """Toplu yuklemede kabul edilmeyen tek bir kaydin hatasi."""

    index: int = Field(..., description="Gonderilen dizideki sira numarasi (0'dan baslar).")
    account_id: int
    detail: str


class TransactionBulkResponse(BaseModel):
    """Toplu yukleme sonucu ozeti."""

    total: int = Field(..., description="Gonderilen kayit sayisi.")
    created: int = Field(..., description="Basariyla kaydedilen islem sayisi.")
    failed: int = Field(..., description="Kurallara takilan kayit sayisi.")
    created_ids: list[int] = Field(default_factory=list)
    errors: list[BulkItemError] = Field(default_factory=list)
