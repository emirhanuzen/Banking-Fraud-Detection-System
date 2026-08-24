"""Test altyapisi: AYRI bir test veritabani, izole session ve sahte kuyruk.

Testler uygulamanin kendi veritabanina DOKUNMAZ. Ayarlardaki TEST_DATABASE_URL
kullanilir; verilmemisse "<POSTGRES_DB>_test" adiyla ayri bir veritabani
olusturulur. Her test kendi transaction'i icinde calisir ve sonunda geri
alinir; boylece testler birbirini etkilemez.
"""
from collections.abc import Generator
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.core.security import create_access_token, get_password_hash
from app.db.database import Base, get_db
from app.main import app
from app.models.account import Account
from app.models.enums import AccountStatus, RiskLevel, TransactionType, UserRole
from app.models.transaction import Transaction
from app.models.user import User


def _test_database_url():
    """Testlerin kullanacagi veritabani adresi."""
    if settings.TEST_DATABASE_URL:
        return make_url(settings.TEST_DATABASE_URL)
    return make_url(settings.database_url).set(database=f"{settings.POSTGRES_DB}_test")


def _ensure_database(url) -> None:
    """Test veritabani yoksa olusturur (CREATE DATABASE transaction disinda calisir)."""
    yonetim_url = url.set(database="postgres")
    engine = create_engine(yonetim_url, isolation_level="AUTOCOMMIT", future=True)
    with engine.connect() as connection:
        var_mi = connection.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :ad"), {"ad": url.database}
        ).scalar()
        if not var_mi:
            connection.execute(text(f'CREATE DATABASE "{url.database}"'))
    engine.dispose()


@pytest.fixture(scope="session")
def engine() -> Generator[Engine, None, None]:
    """Test veritabanini hazirlar; tablolar oturum sonunda silinir."""
    url = _test_database_url()
    _ensure_database(url)
    test_engine = create_engine(url, pool_pre_ping=True, future=True)
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    yield test_engine
    Base.metadata.drop_all(bind=test_engine)
    test_engine.dispose()


@pytest.fixture
def db(engine: Engine) -> Generator[Session, None, None]:
    """Her testi kendi transaction'inda calistirir ve sonunda geri alir.

    Servis katmani commit() cagirdigi icin session, disaridaki transaction'a
    SAVEPOINT ile baglanir; testin sonunda tek bir rollback her seyi temizler.
    """
    connection = engine.connect()
    transaction = connection.begin()
    TestSession = sessionmaker(
        bind=connection,
        autoflush=False,
        future=True,
        join_transaction_mode="create_savepoint",
    )
    session = TestSession()
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture(autouse=True)
def sahte_kuyruk(monkeypatch: pytest.MonkeyPatch) -> dict[str, list]:
    """Celery ve RabbitMQ'yu devre disi birakir.

    Testler broker'a ihtiyac duymadan calisir; hangi gorevin kuyruga
    birakildigi ve hangi olayin yayinlandigi kayit altina alinir.
    """
    kuyruk: dict[str, list] = {"gorevler": [], "olaylar": []}

    class SahteSonuc:
        def __init__(self, task_id: str) -> None:
            self.id = task_id

    def sahte_delay(gorev_adi: str):
        def _delay(*args, **kwargs):
            kuyruk["gorevler"].append((gorev_adi, args, kwargs))
            return SahteSonuc(f"test-task-{len(kuyruk['gorevler'])}")

        return _delay

    from app.tasks import fraud_tasks, transaction_tasks

    for modul, ad in (
        (fraud_tasks, "analyze_transaction_task"),
        (fraud_tasks, "analyze_transactions_task"),
        (transaction_tasks, "import_transactions_task"),
        (transaction_tasks, "import_transactions_csv_task"),
    ):
        monkeypatch.setattr(getattr(modul, ad), "delay", sahte_delay(ad))

    def sahte_publish(routing_key: str, data: dict) -> bool:
        kuyruk["olaylar"].append((routing_key, data))
        return True

    # fraud_service fonksiyonu kendi ad alanina almis; orada degistirilmeli.
    monkeypatch.setattr("app.services.fraud_service.publish_event", sahte_publish)
    monkeypatch.setattr("app.core.events.publish_event", sahte_publish)
    return kuyruk


@pytest.fixture
def client(db: Session) -> Generator[TestClient, None, None]:
    """Uygulamayi test veritabanina bagli calistiran HTTP istemcisi."""

    def get_db_override() -> Generator[Session, None, None]:
        yield db

    app.dependency_overrides[get_db] = get_db_override
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


# --- Kullanici / token yardimcilari ------------------------------------------


@pytest.fixture
def kullanici_olustur(db: Session):
    """Verilen rolde kullanici olusturan yardimci."""
    sayac = {"n": 0}

    def _olustur(role: UserRole = UserRole.VIEWER, sifre: str = "Parola1234") -> User:
        sayac["n"] += 1
        user = User(
            username=f"{role.value}_{sayac['n']}",
            email=f"{role.value}{sayac['n']}@ornek.com",
            full_name="Test Kullanici",
            hashed_password=get_password_hash(sifre),
            role=role,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user

    return _olustur


@pytest.fixture
def basliklar(kullanici_olustur):
    """Verilen rol icin Authorization basligi uretir."""

    def _basliklar(role: UserRole = UserRole.VIEWER) -> dict[str, str]:
        user = kullanici_olustur(role)
        token = create_access_token(
            username=user.username, user_id=user.id, role=user.role.value
        )
        return {"Authorization": f"Bearer {token}"}

    return _basliklar


@pytest.fixture
def admin_basliklari(basliklar) -> dict[str, str]:
    return basliklar(UserRole.ADMIN)


@pytest.fixture
def analist_basliklari(basliklar) -> dict[str, str]:
    return basliklar(UserRole.FRAUD_ANALYST)


@pytest.fixture
def izleyici_basliklari(basliklar) -> dict[str, str]:
    return basliklar(UserRole.VIEWER)


# --- Alan nesneleri ----------------------------------------------------------


@pytest.fixture
def hesap_olustur(db: Session):
    """Test icin banka hesabi uretir."""
    sayac = {"n": 0}

    def _olustur(
        bakiye: str = "10000.00",
        status: AccountStatus = AccountStatus.AKTIF,
        risk_level: RiskLevel = RiskLevel.DUSUK,
    ) -> Account:
        sayac["n"] += 1
        account = Account(
            account_number=f"TR{sayac['n']:014d}",
            owner_name="Test Sahibi",
            balance=Decimal(bakiye),
            status=status,
            risk_level=risk_level,
        )
        db.add(account)
        db.commit()
        db.refresh(account)
        return account

    return _olustur


@pytest.fixture
def islem_ekle(db: Session):
    """Belirtilen zaman/tutar/konumla islem yazar (kural testleri icin)."""

    def _ekle(
        account: Account,
        amount: str = "100.00",
        dakika_once: int = 60,
        location: str | None = None,
        transaction_type: TransactionType = TransactionType.YATIRMA,
    ) -> Transaction:
        transaction = Transaction(
            account_id=account.id,
            amount=Decimal(amount),
            transaction_type=transaction_type,
            timestamp=datetime.now(timezone.utc) - timedelta(minutes=dakika_once),
            location=location,
        )
        db.add(transaction)
        db.commit()
        db.refresh(transaction)
        return transaction

    return _ekle
