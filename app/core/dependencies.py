"""FastAPI dependency'leri: token dogrulama ve rol bazli yetkilendirme.

Kullanici bilgisi ve rolu dogrudan JWT payload'indan okunur; yetki kontrolu
icin veritabanina ekstra sorgu ATILMAZ.
"""
from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer

from app.core.config import settings
from app.core.security import InvalidTokenError, decode_access_token
from app.models.enums import UserRole
from app.schemas.user import TokenData

oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{settings.API_V1_PREFIX}/auth/login")
# Token'in zorunlu olmadigi tek yer kayit endpointi; orada varsa okunur, yoksa gecilir.
optional_oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl=f"{settings.API_V1_PREFIX}/auth/login", auto_error=False
)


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


def get_optional_user(
    token: Annotated[str | None, Depends(optional_oauth2_scheme)]
) -> TokenData | None:
    """Token varsa kullaniciyi doner, yoksa None; gecersiz token da None sayilir."""
    if not token:
        return None
    try:
        payload = decode_access_token(token)
        return TokenData(
            user_id=payload["uid"], username=payload["sub"], role=UserRole(payload["role"])
        )
    except (InvalidTokenError, ValueError):
        return None


def require_roles(*roles: UserRole) -> Callable[[TokenData], TokenData]:
    """Verilen rollerden birine sahip kullanicilara izin veren dependency uretir.

    Rol, token payload'indan gelir; kontrol icin veritabanina sorgu atilmaz.
    """
    allowed = frozenset(roles)
    role_names = ", ".join(role.value for role in roles)

    def role_checker(current_user: CurrentUser) -> TokenData:
        if current_user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Bu islem icin yetkiniz yok. Gereken rol(ler): {role_names}.",
            )
        return current_user

    return role_checker


CurrentUser = Annotated[TokenData, Depends(get_current_user)]
OptionalUser = Annotated[TokenData | None, Depends(get_optional_user)]

# Sik kullanilan rol gruplari - endpoint'ler bu takma adlarla korunur.
AdminUser = Annotated[TokenData, Depends(require_roles(UserRole.ADMIN))]
# Islem/analiz akisini yoneten ekip
FraudTeamUser = Annotated[
    TokenData, Depends(require_roles(UserRole.ADMIN, UserRole.FRAUD_ANALYST))
]
# Uyari incelemesi ve hesap durumu uyum gorevlisini de kapsar
ComplianceUser = Annotated[
    TokenData,
    Depends(
        require_roles(UserRole.ADMIN, UserRole.FRAUD_ANALYST, UserRole.COMPLIANCE_OFFICER)
    ),
]
