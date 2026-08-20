"""Transaction is mantigi.

Is kurallari:
- Islem yapilacak hesap var olmali (yoksa AccountNotFoundError).
- Hesap "donduruldu" durumundaysa yeni islem kabul edilmez (AccountFrozenError).
"""
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AccountFrozenError, AccountNotFoundError
from app.models.account import Account
from app.models.enums import AccountStatus, TransactionStatus, TransactionType
from app.models.transaction import Transaction
from app.schemas.transaction import TransactionCreate, TransactionUpdate


def _get_account_or_raise(db: Session, account_id: int) -> Account:
    account = db.get(Account, account_id)
    if account is None:
        raise AccountNotFoundError(account_id)
    return account


def ensure_account_accepts_transaction(db: Session, account_id: int) -> Account:
    """Hesabin islem kabul edip etmedigini dogrular ve hesabi dondurur."""
    account = _get_account_or_raise(db, account_id)
    if account.status is AccountStatus.DONDURULDU:
        raise AccountFrozenError(account.account_number)
    return account


def get_transaction(db: Session, transaction_id: int) -> Transaction | None:
    return db.get(Transaction, transaction_id)


def list_transactions(
    db: Session,
    skip: int = 0,
    limit: int = 50,
    account_id: int | None = None,
    transaction_type: TransactionType | None = None,
    transaction_status: TransactionStatus | None = None,
) -> list[Transaction]:
    stmt = select(Transaction).order_by(Transaction.timestamp.desc(), Transaction.id.desc())
    if account_id is not None:
        stmt = stmt.where(Transaction.account_id == account_id)
    if transaction_type is not None:
        stmt = stmt.where(Transaction.transaction_type == transaction_type)
    if transaction_status is not None:
        stmt = stmt.where(Transaction.status == transaction_status)
    stmt = stmt.offset(skip).limit(limit)
    return list(db.execute(stmt).scalars().all())


def build_transaction(payload: TransactionCreate) -> Transaction:
    """Sema nesnesinden ORM nesnesi uretir (henuz veritabanina yazmaz)."""
    data = payload.model_dump()
    timestamp: datetime | None = data.pop("timestamp", None)
    transaction = Transaction(**data)
    if timestamp is not None:
        transaction.timestamp = timestamp
    return transaction


def create_transaction(db: Session, payload: TransactionCreate) -> Transaction:
    """Tek bir islem olusturur; once hesap kurallarini dogrular."""
    ensure_account_accepts_transaction(db, payload.account_id)
    transaction = build_transaction(payload)
    db.add(transaction)
    db.commit()
    db.refresh(transaction)
    return transaction


def update_transaction_status(
    db: Session, transaction: Transaction, payload: TransactionUpdate
) -> Transaction:
    transaction.status = payload.status
    db.commit()
    db.refresh(transaction)
    return transaction


def delete_transaction(db: Session, transaction: Transaction) -> None:
    db.delete(transaction)
    db.commit()
