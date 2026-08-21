"""Kullanici ve kimlik dogrulama semalari."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.enums import UserRole


class UserBase(BaseModel):
    username: str = Field(..., min_length=3, max_length=50, examples=["emirhanuzen"])
    email: EmailStr = Field(..., examples=["emirhan@ornek.com"])
    full_name: str | None = Field(default=None, max_length=120)


class UserCreate(UserBase):
    # bcrypt 72 bayttan uzun sifreleri sessizce kirpar; sinir semada da uygulanir.
    password: str = Field(..., min_length=8, max_length=72)
    role: UserRole = Field(
        default=UserRole.VIEWER, description="Belirtilmezse en dusuk yetkili rol atanir."
    )


class UserResponse(UserBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    role: UserRole
    is_active: bool
    created_at: datetime


class Token(BaseModel):
    """Basarili girisin donusu."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int = Field(..., description="Token'in gecerlilik suresi (saniye).")
    role: UserRole


class TokenData(BaseModel):
    """Token payload'indan cozulen kullanici bilgisi.

    Yetkilendirme bu veriyle yapilir; rol icin veritabanina sorgu atilmaz.
    """

    user_id: int
    username: str
    role: UserRole
