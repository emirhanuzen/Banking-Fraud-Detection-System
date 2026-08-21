"""Kimlik dogrulama endpoint tanimlari (kayit / giris)."""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.dependencies import CurrentUser
from app.core.security import TOKEN_TYPE, create_access_token
from app.db.database import get_db
from app.schemas.user import Token, TokenData, UserCreate, UserResponse
from app.services import user_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(payload: UserCreate, db: Session = Depends(get_db)) -> UserResponse:
    """Yeni kullanici kaydi olusturur."""
    if user_service.get_by_username(db, payload.username):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"'{payload.username}' kullanici adi zaten alinmis.",
        )
    if user_service.get_by_email(db, str(payload.email)):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Bu e-posta adresi zaten kayitli.",
        )
    return user_service.create_user(db, payload)


@router.post("/login", response_model=Token)
def login(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: Session = Depends(get_db),
) -> Token:
    """Kullanici adi ve sifre ile JWT uretir."""
    user = user_service.authenticate(db, form_data.username, form_data.password)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Kullanici adi veya sifre hatali.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Bu hesap pasif durumda."
        )

    token = create_access_token(username=user.username, user_id=user.id, role=user.role.value)
    return Token(
        access_token=token,
        token_type=TOKEN_TYPE,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        role=user.role,
    )


@router.get("/me", response_model=TokenData)
def read_me(current_user: CurrentUser) -> TokenData:
    """Token'daki kullanici bilgisini doner (veritabanina sorgu atmaz)."""
    return current_user
