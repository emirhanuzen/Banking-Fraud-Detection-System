"""Transaction endpoint tanimlari."""
from typing import Annotated

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.enums import TransactionStatus, TransactionType
from app.schemas.transaction import (
    TransactionBulkResponse,
    TransactionCreate,
    TransactionResponse,
    TransactionUpdate,
)
from app.services import transaction_service

router = APIRouter(prefix="/transactions", tags=["transactions"])


@router.post("", response_model=TransactionResponse, status_code=status.HTTP_201_CREATED)
def create_transaction(
    payload: TransactionCreate, db: Session = Depends(get_db)
) -> TransactionResponse:
    """Tek bir islem kaydeder.

    Hesap yoksa 404, hesap donduruldu ise 409 doner.
    """
    return transaction_service.create_transaction(db, payload)


@router.post(
    "/bulk",
    response_model=TransactionBulkResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Toplu islem yukleme",
)
def create_transactions_bulk(
    payloads: Annotated[list[TransactionCreate], Body(min_length=1, max_length=5000)],
    db: Session = Depends(get_db),
) -> TransactionBulkResponse:
    """JSON dizisi halinde gonderilen islemleri kaydeder.

    Kurallara takilan kayitlar (hesap yok / hesap donduruldu) atlanir; yanitta
    hangi kaydin neden reddedildigi sira numarasiyla birlikte bildirilir.
    """
    return transaction_service.create_transactions_bulk(db, payloads)

@router.get("", response_model=list[TransactionResponse])
def list_transactions(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    account_id: int | None = Query(None, gt=0),
    transaction_type: TransactionType | None = Query(None, alias="type"),
    transaction_status: TransactionStatus | None = Query(None, alias="status"),
    db: Session = Depends(get_db),
) -> list[TransactionResponse]:
    """Islemleri listeler; hesaba, tipe ve duruma gore filtreler."""
    return transaction_service.list_transactions(
        db,
        skip=skip,
        limit=limit,
        account_id=account_id,
        transaction_type=transaction_type,
        transaction_status=transaction_status,
    )


@router.get("/{transaction_id}", response_model=TransactionResponse)
def get_transaction(transaction_id: int, db: Session = Depends(get_db)) -> TransactionResponse:
    transaction = transaction_service.get_transaction(db, transaction_id)
    if transaction is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Islem bulunamadi.")
    return transaction


@router.patch("/{transaction_id}", response_model=TransactionResponse)
def update_transaction_status(
    transaction_id: int, payload: TransactionUpdate, db: Session = Depends(get_db)
) -> TransactionResponse:
    """Islemin durumunu gunceller (onaylandi/reddedildi)."""
    transaction = transaction_service.get_transaction(db, transaction_id)
    if transaction is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Islem bulunamadi.")
    return transaction_service.update_transaction_status(db, transaction, payload)


@router.delete("/{transaction_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_transaction(transaction_id: int, db: Session = Depends(get_db)) -> None:
    transaction = transaction_service.get_transaction(db, transaction_id)
    if transaction is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Islem bulunamadi.")
    transaction_service.delete_transaction(db, transaction)
