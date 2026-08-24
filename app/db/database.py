"""SQLAlchemy engine, session ve Base tanimlari."""
from collections.abc import Generator
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings

engine = create_engine(
    settings.database_url, pool_pre_ping=True, future=True, echo=settings.DEBUG
)

SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, future=True)


class Base(DeclarativeBase):
    """Tum ORM modelleri icin ortak taban sinif."""


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency: istek basina bir DB session'i acar ve kapatir."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def session_scope() -> Generator[Session, None, None]:
    """Celery worker'i icin session yoneticisi.

    FastAPI disinda (dependency injection olmayan yerlerde) kullanilir; hata
    durumunda rollback yapar ve session'i her kosulda kapatir.
    """
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
