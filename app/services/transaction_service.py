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
from app.schemas.transaction import (
    BulkItemError,
    TransactionBulkResponse,
    TransactionCreate,
    TransactionUpdate,
)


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


def create_transactions_bulk(
    db: Session, payloads: list[TransactionCreate]
) -> TransactionBulkResponse:
    """Birden fazla islemi tek seferde kaydeder.

    Kurallara takilan kayitlar (hesap yok / hesap donduruldu) atlanir, kalan
    kayitlar yazilir; sonuc ozetinde hangi kaydin neden reddedildigi bildirilir.
    Ilgili hesaplar tek sorguda cekilerek kayit basina sorgu atilmasi onlenir.
    """
    account_ids = {payload.account_id for payload in payloads}
    accounts: dict[int, Account] = {
        account.id: account
        for account in db.execute(
            select(Account).where(Account.id.in_(account_ids))
        ).scalars()
    }

    accepted: list[Transaction] = []
    errors: list[BulkItemError] = []

    for index, payload in enumerate(payloads):
        account = accounts.get(payload.account_id)
        if account is None:
            errors.append(
                BulkItemError(
                    index=index,
                    account_id=payload.account_id,
                    detail=str(AccountNotFoundError(payload.account_id)),
                )
            )
            continue
        if account.status is AccountStatus.DONDURULDU:
            errors.append(
                BulkItemError(
                    index=index,
                    account_id=payload.account_id,
                    detail=str(AccountFrozenError(account.account_number)),
                )
            )
            continue
        accepted.append(build_transaction(payload))

    created_ids: list[int] = []
    if accepted:
        db.add_all(accepted)
        db.flush()  # id'ler commit oncesi atansin
        created_ids = [transaction.id for transaction in accepted]
        db.commit()

    return TransactionBulkResponse(
        total=len(payloads),
        created=len(created_ids),
        failed=len(errors),
        created_ids=created_ids,
        errors=errors,
    )
