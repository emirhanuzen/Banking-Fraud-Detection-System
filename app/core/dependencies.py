"""FastAPI dependency'leri: token dogrulama ve rol bazli yetkilendirme.

Kullanici bilgisi ve rolu dogrudan JWT payload'indan okunur; yetki kontrolu
icin veritabanina ekstra sorgu ATILMAZ.
"""
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer

from app.core.config import settings
from app.core.security import InvalidTokenError, decode_access_token
from app.models.enums import UserRole
from app.schemas.user import TokenData

oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{settings.API_V1_PREFIX}/auth/login")


def get_current_user(token: Annotated[str, Depends(oauth2_scheme)]) -> TokenData:
    """Authorization basligindaki token'i cozer ve kullanici bilgisini doner."""
    try:
        payload = decode_access_token(token)
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    try:
        return TokenData(
            user_id=payload["uid"], username=payload["sub"], role=UserRole(payload["role"])
        )
    except ValueError as exc:
        # Token'daki rol artik tanimli degilse (rol adi degismis olabilir)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token'daki rol taninmiyor.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


CurrentUser = Annotated[TokenData, Depends(get_current_user)]
