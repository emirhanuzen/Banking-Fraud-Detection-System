"""Transaction endpoint tanimlari."""
from pathlib import Path
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Body, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.dependencies import AdminUser, CurrentUser, FraudTeamUser
from app.db.database import get_db
from app.models.enums import TransactionStatus, TransactionType
from app.schemas.task import TaskQueuedResponse
from app.schemas.transaction import (
    TransactionCreate,
    TransactionResponse,
    TransactionUpdate,
)
from app.services import transaction_service
from app.tasks.fraud_tasks import analyze_transaction_task
from app.tasks.transaction_tasks import import_transactions_csv_task, import_transactions_task

router = APIRouter(prefix="/transactions", tags=["transactions"])

# Yuklenen dosyalar diske alinir; worker ayni dizini paylasir (docker volume).
UPLOAD_DIR = Path(settings.UPLOAD_DIR)
# Dosya tek seferde bellege alinmasin diye 1 MB'lik parcalar halinde yazilir.
FILE_COPY_CHUNK = 1024 * 1024


def _status_url(task_id: str) -> str:
    return f"{settings.API_V1_PREFIX}/tasks/{task_id}"


@router.post("", response_model=TransactionResponse, status_code=status.HTTP_201_CREATED)
def create_transaction(
    payload: TransactionCreate, current_user: FraudTeamUser, db: Session = Depends(get_db)
) -> TransactionResponse:
    """Tek bir islem kaydeder ve sahtecilik analizini kuyruga birakir.

    Hesap yoksa 404, hesap donduruldu ise 409 doner.
    """
    transaction = transaction_service.create_transaction(db, payload)
    # Kural motoru istegi bekletmesin diye analiz worker'a devredilir.
    analyze_transaction_task.delay(transaction.id)
    return transaction


@router.post(
    "/bulk",
    response_model=TaskQueuedResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Toplu islem yukleme (asenkron)",
)
def create_transactions_bulk(
    payloads: Annotated[list[TransactionCreate], Body(min_length=1, max_length=5000)],
    current_user: FraudTeamUser,
) -> TaskQueuedResponse:
    """JSON dizisi halinde gonderilen islemleri kuyruga birakir.

    Istek beklemeden 202 doner; kayitlar Celery worker'inda islenir. Sonuc
    `status_url` adresinden gorev kimligiyle sorgulanir.
    """
    records = [payload.model_dump(mode="json") for payload in payloads]
    task = import_transactions_task.delay(records)
    return TaskQueuedResponse(
        task_id=task.id,
        accepted=len(records),
        message=f"{len(records)} kayit kuyruga alindi.",
        status_url=_status_url(task.id),
    )


@router.post(
    "/bulk/csv",
    response_model=TaskQueuedResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="CSV dosyasindan toplu islem yukleme (asenkron)",
)
async def upload_transactions_csv(
    file: Annotated[UploadFile, File(description="account_id, amount, transaction_type sutunlari zorunlu.")],
    current_user: FraudTeamUser,
) -> TaskQueuedResponse:
    """CSV dosyasini diske alir ve isleme gorevini kuyruga birakir.

    Dosya worker tarafinda pandas ile 5000 satirlik parcalar halinde okunur;
    boylece yuz binlerce satirlik dosyalar da bellege sigar.
    """
    filename = (file.filename or "").replace("\\", "/")
    if not filename.lower().endswith(".csv"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Sadece .csv uzantili dosyalar kabul edilir.",
        )

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    target = UPLOAD_DIR / f"{uuid4().hex}_{Path(filename).name}"
    with target.open("wb") as buffer:
        while chunk := await file.read(FILE_COPY_CHUNK):
            buffer.write(chunk)

    task = import_transactions_csv_task.delay(str(target))
    return TaskQueuedResponse(
        task_id=task.id,
        accepted=-1,
        message=f"'{Path(filename).name}' dosyasi kuyruga alindi.",
        status_url=_status_url(task.id),
    )


@router.get("", response_model=list[TransactionResponse])
def list_transactions(
    current_user: CurrentUser,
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
def get_transaction(
    transaction_id: int, current_user: CurrentUser, db: Session = Depends(get_db)
) -> TransactionResponse:
    transaction = transaction_service.get_transaction(db, transaction_id)
    if transaction is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Islem bulunamadi.")
    return transaction


@router.patch("/{transaction_id}", response_model=TransactionResponse)
def update_transaction_status(
    transaction_id: int,
    payload: TransactionUpdate,
    current_user: FraudTeamUser,
    db: Session = Depends(get_db),
) -> TransactionResponse:
    """Islemin durumunu gunceller (onaylandi/reddedildi)."""
    transaction = transaction_service.get_transaction(db, transaction_id)
    if transaction is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Islem bulunamadi.")
    return transaction_service.update_transaction_status(db, transaction, payload)


@router.delete("/{transaction_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_transaction(
    transaction_id: int, current_user: AdminUser, db: Session = Depends(get_db)
) -> None:
    transaction = transaction_service.get_transaction(db, transaction_id)
    if transaction is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Islem bulunamadi.")
    transaction_service.delete_transaction(db, transaction)
