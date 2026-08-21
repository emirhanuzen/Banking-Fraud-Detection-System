"""Account endpoint tanimlari - is mantigi icin daima service katmanini cagirir."""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.dependencies import AdminUser, ComplianceUser, CurrentUser
from app.db.database import get_db
from app.models.enums import AccountStatus
from app.schemas.account import AccountCreate, AccountResponse, AccountUpdate
from app.services import account_service

router = APIRouter(prefix="/accounts", tags=["accounts"])


@router.post("", response_model=AccountResponse, status_code=status.HTTP_201_CREATED)
def create_account(
    payload: AccountCreate, current_user: AdminUser, db: Session = Depends(get_db)
) -> AccountResponse:
    """Yeni banka hesabi olusturur (sadece admin)."""
    if account_service.get_account_by_number(db, payload.account_number):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"'{payload.account_number}' numarali hesap zaten mevcut.",
        )
    return account_service.create_account(db, payload)


@router.get("", response_model=list[AccountResponse])
def list_accounts(
    current_user: CurrentUser,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    account_status: AccountStatus | None = Query(None, alias="status"),
    db: Session = Depends(get_db),
) -> list[AccountResponse]:
    """Hesaplari listeler; istege bagli olarak duruma gore filtreler."""
    return account_service.list_accounts(db, skip=skip, limit=limit, status=account_status)


@router.get("/{account_id}", response_model=AccountResponse)
def get_account(
    account_id: int, current_user: CurrentUser, db: Session = Depends(get_db)
) -> AccountResponse:
    """Tek bir hesabin detayini getirir."""
    account = account_service.get_account(db, account_id)
    if account is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hesap bulunamadi.")
    return account


@router.patch("/{account_id}", response_model=AccountResponse)
def update_account(
    account_id: int,
    payload: AccountUpdate,
    current_user: ComplianceUser,
    db: Session = Depends(get_db),
) -> AccountResponse:
    """Hesap bilgilerini kismi olarak gunceller (durum/risk degisikligi dahil)."""
    account = account_service.get_account(db, account_id)
    if account is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hesap bulunamadi.")
    return account_service.update_account(db, account, payload)


@router.delete("/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(
    account_id: int, current_user: AdminUser, db: Session = Depends(get_db)
) -> None:
    """Hesabi siler (sadece admin)."""
    account = account_service.get_account(db, account_id)
    if account is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hesap bulunamadi.")
    account_service.delete_account(db, account)
