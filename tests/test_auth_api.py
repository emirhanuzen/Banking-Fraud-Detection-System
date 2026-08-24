"""Kayit / giris / yetkilendirme entegrasyon testleri."""
from fastapi.testclient import TestClient

from app.core.config import settings
from app.models.enums import UserRole

API = settings.API_V1_PREFIX


def _kayit_govdesi(**degisiklikler) -> dict:
    govde = {
        "username": "yenikullanici",
        "email": "yeni@ornek.com",
        "full_name": "Yeni Kullanici",
        "password": "Parola1234",
    }
    govde.update(degisiklikler)
    return govde


def test_ilk_kullanici_admin_olarak_kayit_olabilir(client: TestClient) -> None:
    """Sistemdeki ilk kullanici, token olmadan admin rolu alabilir."""
    yanit = client.post(f"{API}/auth/register", json=_kayit_govdesi(role="admin"))
    assert yanit.status_code == 201
    govde = yanit.json()
    assert govde["role"] == "admin"
    assert govde["is_active"] is True
    assert "password" not in govde and "hashed_password" not in govde


def test_ikinci_kullanici_kendine_admin_rolu_veremez(
    client: TestClient, kullanici_olustur
) -> None:
    kullanici_olustur(UserRole.VIEWER)
    yanit = client.post(f"{API}/auth/register", json=_kayit_govdesi(role="admin"))
    assert yanit.status_code == 403


def test_admin_ayricalikli_rol_atayabilir(client: TestClient, admin_basliklari) -> None:
    yanit = client.post(
        f"{API}/auth/register",
        json=_kayit_govdesi(role="fraud_analyst"),
        headers=admin_basliklari,
    )
    assert yanit.status_code == 201
    assert yanit.json()["role"] == "fraud_analyst"


def test_varsayilan_rol_viewer(client: TestClient) -> None:
    kullanici_olustur = client.post(f"{API}/auth/register", json=_kayit_govdesi())
    assert kullanici_olustur.status_code == 201
    assert kullanici_olustur.json()["role"] == "viewer"


def test_ayni_kullanici_adi_ikinci_kez_kabul_edilmez(client: TestClient) -> None:
    client.post(f"{API}/auth/register", json=_kayit_govdesi())
    yanit = client.post(
        f"{API}/auth/register", json=_kayit_govdesi(email="baska@ornek.com")
    )
    assert yanit.status_code == 409


def test_ayni_eposta_ikinci_kez_kabul_edilmez(client: TestClient) -> None:
    client.post(f"{API}/auth/register", json=_kayit_govdesi())
    yanit = client.post(
        f"{API}/auth/register", json=_kayit_govdesi(username="baskakullanici")
    )
    assert yanit.status_code == 409


def test_kisa_sifre_reddedilir(client: TestClient) -> None:
    yanit = client.post(f"{API}/auth/register", json=_kayit_govdesi(password="kisa"))
    assert yanit.status_code == 422


def test_gecersiz_eposta_reddedilir(client: TestClient) -> None:
    yanit = client.post(f"{API}/auth/register", json=_kayit_govdesi(email="eposta-degil"))
    assert yanit.status_code == 422


def test_giris_basarili_token_doner(client: TestClient) -> None:
    client.post(f"{API}/auth/register", json=_kayit_govdesi())
    yanit = client.post(
        f"{API}/auth/login", data={"username": "yenikullanici", "password": "Parola1234"}
    )
    assert yanit.status_code == 200
    govde = yanit.json()
    assert govde["token_type"] == "bearer"
    assert govde["role"] == "viewer"
    assert govde["expires_in"] == settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    assert govde["access_token"]


def test_yanlis_sifre_401_doner(client: TestClient) -> None:
    client.post(f"{API}/auth/register", json=_kayit_govdesi())
    yanit = client.post(
        f"{API}/auth/login", data={"username": "yenikullanici", "password": "YanlisParola"}
    )
    assert yanit.status_code == 401


def test_olmayan_kullanici_401_doner(client: TestClient) -> None:
    yanit = client.post(
        f"{API}/auth/login", data={"username": "kimseyok", "password": "Parola1234"}
    )
    assert yanit.status_code == 401


def test_pasif_hesap_giris_yapamaz(client: TestClient, kullanici_olustur, db) -> None:
    user = kullanici_olustur(UserRole.VIEWER)
    user.is_active = False
    db.commit()
    yanit = client.post(
        f"{API}/auth/login", data={"username": user.username, "password": "Parola1234"}
    )
    assert yanit.status_code == 403


def test_me_tokensiz_401(client: TestClient) -> None:
    assert client.get(f"{API}/auth/me").status_code == 401


def test_me_gecersiz_token_401(client: TestClient) -> None:
    yanit = client.get(f"{API}/auth/me", headers={"Authorization": "Bearer bozuk.token"})
    assert yanit.status_code == 401


def test_me_token_ile_kullanici_bilgisi_doner(
    client: TestClient, analist_basliklari
) -> None:
    yanit = client.get(f"{API}/auth/me", headers=analist_basliklari)
    assert yanit.status_code == 200
    assert yanit.json()["role"] == "fraud_analyst"


def test_kullanici_listesi_sadece_admin(
    client: TestClient, admin_basliklari, izleyici_basliklari
) -> None:
    assert client.get(f"{API}/auth/users").status_code == 401
    assert client.get(f"{API}/auth/users", headers=izleyici_basliklari).status_code == 403
    yanit = client.get(f"{API}/auth/users", headers=admin_basliklari)
    assert yanit.status_code == 200
    assert len(yanit.json()) >= 1
