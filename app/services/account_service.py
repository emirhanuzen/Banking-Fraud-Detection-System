"""Account is mantigi - veritabani erisimi yalnizca bu katmanda yapilir."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.account import Account
from app.models.enums import AccountStatus
from app.schemas.account import AccountCreate, AccountUpdate


def get_account(db: Session, account_id: int) -> Account | None:
    return db.get(Account, account_id)


def get_account_by_number(db: Session, account_number: str) -> Account | None:
    stmt = select(Account).where(Account.account_number == account_number)
    return db.execute(stmt).scalar_one_or_none()


def list_accounts(
    db: Session,
    skip: int = 0,
    limit: int = 50,
    status: AccountStatus | None = None,
) -> list[Account]:
    stmt = select(Account).order_by(Account.id)
    if status is not None:
        stmt = stmt.where(Account.status == status)
    stmt = stmt.offset(skip).limit(limit)
    return list(db.execute(stmt).scalars().all())


def create_account(db: Session, payload: AccountCreate) -> Account:
    account = Account(**payload.model_dump())
    db.add(account)
    db.commit()
    db.refresh(account)
    return account


def update_account(db: Session, account: Account, payload: AccountUpdate) -> Account:
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(account, field, value)
    db.commit()
    db.refresh(account)
    return account


def delete_account(db: Session, account: Account) -> None:
    db.delete(account)
    db.commit()


def set_status(db: Session, account: Account, status: AccountStatus) -> Account:
    """Hesap durumunu degistirir (ornegin sahtecilik nedeniyle dondurma)."""
    account.status = status
    db.commit()
    db.refresh(account)
    return account
