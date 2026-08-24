"""Hesap (Account) CRUD ve rol yetkilendirme entegrasyon testleri."""
from fastapi.testclient import TestClient

from app.core.config import settings
from app.models.enums import AccountStatus

API = settings.API_V1_PREFIX

YENI_HESAP = {
    "account_number": "TR330006100519",
    "owner_name": "Emirhan Uzen",
    "balance": "2500.50",
}


def test_admin_hesap_olusturur(client: TestClient, admin_basliklari) -> None:
    yanit = client.post(f"{API}/accounts", json=YENI_HESAP, headers=admin_basliklari)
    assert yanit.status_code == 201
    govde = yanit.json()
    assert govde["account_number"] == YENI_HESAP["account_number"]
    assert govde["status"] == "aktif"
    assert govde["risk_level"] == "dusuk"
    assert govde["id"] > 0


def test_hesap_olusturma_tokensiz_401(client: TestClient) -> None:
    assert client.post(f"{API}/accounts", json=YENI_HESAP).status_code == 401


def test_izleyici_hesap_olusturamaz(client: TestClient, izleyici_basliklari) -> None:
    yanit = client.post(f"{API}/accounts", json=YENI_HESAP, headers=izleyici_basliklari)
    assert yanit.status_code == 403


def test_analist_hesap_olusturamaz(client: TestClient, analist_basliklari) -> None:
    """Hesap acmak yalnizca admin yetkisidir."""
    yanit = client.post(f"{API}/accounts", json=YENI_HESAP, headers=analist_basliklari)
    assert yanit.status_code == 403


def test_ayni_hesap_numarasi_ikinci_kez_kabul_edilmez(
    client: TestClient, admin_basliklari
) -> None:
    client.post(f"{API}/accounts", json=YENI_HESAP, headers=admin_basliklari)
    yanit = client.post(f"{API}/accounts", json=YENI_HESAP, headers=admin_basliklari)
    assert yanit.status_code == 409


def test_negatif_bakiye_reddedilir(client: TestClient, admin_basliklari) -> None:
    yanit = client.post(
        f"{API}/accounts",
        json={**YENI_HESAP, "balance": "-1.00"},
        headers=admin_basliklari,
    )
    assert yanit.status_code == 422


def test_kisa_hesap_numarasi_reddedilir(client: TestClient, admin_basliklari) -> None:
    yanit = client.post(
        f"{API}/accounts", json={**YENI_HESAP, "account_number": "TR1"}, headers=admin_basliklari
    )
    assert yanit.status_code == 422


def test_hesap_listelenir_ve_duruma_gore_filtrelenir(
    client: TestClient, izleyici_basliklari, hesap_olustur
) -> None:
    hesap_olustur()
    hesap_olustur(status=AccountStatus.DONDURULDU)

    tumu = client.get(f"{API}/accounts", headers=izleyici_basliklari)
    assert tumu.status_code == 200
    assert len(tumu.json()) == 2

    donmus = client.get(
        f"{API}/accounts", params={"status": "donduruldu"}, headers=izleyici_basliklari
    )
    assert [hesap["status"] for hesap in donmus.json()] == ["donduruldu"]


def test_hesap_detayi_getirilir(
    client: TestClient, izleyici_basliklari, hesap_olustur
) -> None:
    hesap = hesap_olustur()
    yanit = client.get(f"{API}/accounts/{hesap.id}", headers=izleyici_basliklari)
    assert yanit.status_code == 200
    assert yanit.json()["account_number"] == hesap.account_number


def test_olmayan_hesap_404(client: TestClient, izleyici_basliklari) -> None:
    assert client.get(f"{API}/accounts/999999", headers=izleyici_basliklari).status_code == 404


def test_uyum_gorevlisi_hesabi_dondurabilir(
    client: TestClient, basliklar, hesap_olustur
) -> None:
    from app.models.enums import UserRole

    hesap = hesap_olustur()
    yanit = client.patch(
        f"{API}/accounts/{hesap.id}",
        json={"status": "donduruldu", "risk_level": "yuksek"},
        headers=basliklar(UserRole.COMPLIANCE_OFFICER),
    )
    assert yanit.status_code == 200
    assert yanit.json()["status"] == "donduruldu"
    assert yanit.json()["risk_level"] == "yuksek"


def test_izleyici_hesap_guncelleyemez(
    client: TestClient, izleyici_basliklari, hesap_olustur
) -> None:
    hesap = hesap_olustur()
    yanit = client.patch(
        f"{API}/accounts/{hesap.id}", json={"owner_name": "Yeni Ad"}, headers=izleyici_basliklari
    )
    assert yanit.status_code == 403


def test_kismi_guncelleme_diger_alanlari_bozmaz(
    client: TestClient, admin_basliklari, hesap_olustur
) -> None:
    hesap = hesap_olustur(bakiye="1000.00")
    yanit = client.patch(
        f"{API}/accounts/{hesap.id}", json={"owner_name": "Yeni Ad"}, headers=admin_basliklari
    )
    assert yanit.status_code == 200
    govde = yanit.json()
    assert govde["owner_name"] == "Yeni Ad"
    assert govde["balance"] == "1000.00"


def test_admin_hesabi_siler(client: TestClient, admin_basliklari, hesap_olustur) -> None:
    hesap = hesap_olustur()
    assert client.delete(f"{API}/accounts/{hesap.id}", headers=admin_basliklari).status_code == 204
    assert client.get(f"{API}/accounts/{hesap.id}", headers=admin_basliklari).status_code == 404


def test_izleyici_hesap_silemez(
    client: TestClient, izleyici_basliklari, hesap_olustur
) -> None:
    hesap = hesap_olustur()
    yanit = client.delete(f"{API}/accounts/{hesap.id}", headers=izleyici_basliklari)
    assert yanit.status_code == 403


def test_hesap_silinince_islemleri_de_silinir(
    client: TestClient, admin_basliklari, hesap_olustur, islem_ekle, db
) -> None:
    """Iliskili kayitlar veritabani seviyesinde cascade ile temizlenir."""
    from app.models.transaction import Transaction

    hesap = hesap_olustur()
    islem_ekle(hesap)
    assert client.delete(f"{API}/accounts/{hesap.id}", headers=admin_basliklari).status_code == 204
    kalan = db.query(Transaction).filter(Transaction.account_id == hesap.id).count()
    assert kalan == 0
