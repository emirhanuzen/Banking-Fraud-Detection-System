"""SQLAlchemy engine, session ve Base tanimlari."""
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings

engine = create_engine(settings.DATABASE_URL, pool_pre_ping=True, future=True)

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
