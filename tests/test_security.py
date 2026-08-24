"""Sifre hashleme ve JWT birim testleri."""
from datetime import timedelta

import pytest
from jose import jwt

from app.core.config import settings
from app.core.security import (
    InvalidTokenError,
    create_access_token,
    decode_access_token,
    get_password_hash,
    verify_password,
)


def test_sifre_hashlenir_ve_dogrulanir() -> None:
    hash_degeri = get_password_hash("Parola1234")
    assert hash_degeri != "Parola1234"
    assert verify_password("Parola1234", hash_degeri)
    assert not verify_password("YanlisParola", hash_degeri)


def test_ayni_sifre_farkli_hash_uretir() -> None:
    """Her hash kendi tuzunu tasir; ayni sifre ayni ciktiyi vermez."""
    assert get_password_hash("Parola1234") != get_password_hash("Parola1234")


def test_token_uretilir_ve_cozulur() -> None:
    token = create_access_token(username="emirhan", user_id=7, role="admin")
    payload = decode_access_token(token)
    assert payload["sub"] == "emirhan"
    assert payload["uid"] == 7
    assert payload["role"] == "admin"
    assert payload["exp"] > payload["iat"]


def test_suresi_dolmus_token_reddedilir() -> None:
    token = create_access_token(
        username="emirhan", user_id=1, role="viewer", expires_delta=timedelta(minutes=-5)
    )
    with pytest.raises(InvalidTokenError):
        decode_access_token(token)


def test_baska_anahtarla_imzalanan_token_reddedilir() -> None:
    """Anahtari bilmeyen biri gecerli gorunumlu token uretemez."""
    sahte = jwt.encode(
        {"sub": "sahte", "uid": 1, "role": "admin", "exp": 9999999999},
        "baska-bir-anahtar" * 3,
        algorithm=settings.ALGORITHM,
    )
    with pytest.raises(InvalidTokenError):
        decode_access_token(sahte)


def test_bozulmus_token_reddedilir() -> None:
    token = create_access_token(username="emirhan", user_id=1, role="viewer")
    with pytest.raises(InvalidTokenError):
        decode_access_token(token + "x")


def test_eksik_alanli_token_reddedilir() -> None:
    """Imza dogru olsa bile beklenen alanlar yoksa token kabul edilmez."""
    eksik = jwt.encode(
        {"sub": "emirhan", "exp": 9999999999}, settings.jwt_secret, algorithm=settings.ALGORITHM
    )
    with pytest.raises(InvalidTokenError):
        decode_access_token(eksik)
