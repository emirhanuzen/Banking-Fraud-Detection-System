"""Sifre hashleme ve JWT uretme/dogrulama yardimcilari.

Sifreler bcrypt ile hashlenir (passlib uzerinden). Token payload'inda kullanici
kimligi, kullanici adi ve ROL tasinir; boylece her istekte rol icin veritabanina
ekstra sorgu atilmaz.
"""
from datetime import datetime, timedelta, timezone
from typing import Any

from jose import JWTError, jwt
from passlib.context import CryptContext

from app.core.config import settings

# bcrypt en fazla 72 bayt isler; daha uzun sifreler semada engellenir.
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

TOKEN_TYPE = "bearer"


class InvalidTokenError(Exception):
    """Token cozulemedi, suresi doldu veya beklenen alanlari tasimiyor."""


def get_password_hash(password: str) -> str:
    """Duz sifreden bcrypt hash'i uretir."""
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Duz sifreyi kayitli hash ile karsilastirir."""
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(
    username: str,
    user_id: int,
    role: str,
    expires_delta: timedelta | None = None,
) -> str:
    """Kullanici bilgilerini iceren imzali JWT uretir."""
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))
    payload: dict[str, Any] = {
        "sub": username,
        "uid": user_id,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any]:
    """Token'i dogrular ve payload'ini doner; gecersizse InvalidTokenError firlatir."""
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.ALGORITHM])
    except JWTError as exc:
        raise InvalidTokenError("Token gecersiz veya suresi dolmus.") from exc

    if not payload.get("sub") or not payload.get("uid") or not payload.get("role"):
        raise InvalidTokenError("Token beklenen alanlari icermiyor.")
    return payload
