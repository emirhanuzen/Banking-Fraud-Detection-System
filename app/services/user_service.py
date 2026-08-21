"""Kullanici is mantigi (kayit ve kimlik dogrulama)."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import get_password_hash, verify_password
from app.models.user import User
from app.schemas.user import UserCreate


def get_user(db: Session, user_id: int) -> User | None:
    return db.get(User, user_id)


def get_by_username(db: Session, username: str) -> User | None:
    stmt = select(User).where(User.username == username)
    return db.execute(stmt).scalar_one_or_none()


def get_by_email(db: Session, email: str) -> User | None:
    stmt = select(User).where(User.email == email)
    return db.execute(stmt).scalar_one_or_none()


def count_users(db: Session) -> int:
    """Kayitli kullanici sayisi (ilk admin kaydinda kullanilir)."""
    return db.execute(select(func.count(User.id))).scalar_one()


def list_users(db: Session, skip: int = 0, limit: int = 50) -> list[User]:
    stmt = select(User).order_by(User.id).offset(skip).limit(limit)
    return list(db.execute(stmt).scalars().all())


def create_user(db: Session, payload: UserCreate) -> User:
    """Yeni kullanici olusturur; sifre bcrypt ile hashlenerek saklanir."""
    user = User(
        username=payload.username,
        email=str(payload.email),
        full_name=payload.full_name,
        hashed_password=get_password_hash(payload.password),
        role=payload.role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def authenticate(db: Session, username: str, password: str) -> User | None:
    """Kullanici adi/sifre dogruysa kullaniciyi doner, degilse None.

    Kullanici bulunamasa bile hash dogrulamasi yapilmaz; ancak "kullanici yok"
    ile "sifre yanlis" ayrimi disariya sizdirilmaz (router tek mesaj doner).
    """
    user = get_by_username(db, username)
    if user is None or not verify_password(password, user.hashed_password):
        return None
    return user
