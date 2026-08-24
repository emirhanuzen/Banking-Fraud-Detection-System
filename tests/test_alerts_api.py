"""Sahtecilik uyarisi endpoint'leri ve rol yetkilendirme testleri."""
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.enums import AlertSeverity, AlertStatus, AlertType, UserRole
from app.models.fraud_alert import FraudAlert

API = settings.API_V1_PREFIX


def _uyari_ekle(
    db: Session,
    account_id: int,
    alert_type: AlertType = AlertType.ANORMAL_TUTAR,
    severity: AlertSeverity = AlertSeverity.YUKSEK,
) -> FraudAlert:
    alert = FraudAlert(
        account_id=account_id,
        alert_type=alert_type,
        severity=severity,
        description="test uyarisi",
    )
    db.add(alert)
    db.commit()
    db.refresh(alert)
    return alert


def test_uyarilar_listelenir_ve_filtrelenir(
    client: TestClient, izleyici_basliklari, hesap_olustur, db
) -> None:
    birinci = hesap_olustur()
    ikinci = hesap_olustur()
    _uyari_ekle(db, birinci.id, AlertType.ANORMAL_TUTAR, AlertSeverity.KRITIK)
    _uyari_ekle(db, birinci.id, AlertType.HIZ_ASIMI, AlertSeverity.YUKSEK)
    _uyari_ekle(db, ikinci.id, AlertType.KONUM_UYUSMAZLIGI, AlertSeverity.YUKSEK)

    tumu = client.get(f"{API}/alerts", headers=izleyici_basliklari)
    assert tumu.status_code == 200
    assert len(tumu.json()) == 3

    hesaba_gore = client.get(
        f"{API}/alerts", params={"account_id": birinci.id}, headers=izleyici_basliklari
    )
    assert len(hesaba_gore.json()) == 2

    ture_gore = client.get(
        f"{API}/alerts", params={"type": "hiz_asimi"}, headers=izleyici_basliklari
    )
    assert [uyari["alert_type"] for uyari in ture_gore.json()] == ["hiz_asimi"]

    oneme_gore = client.get(
        f"{API}/alerts", params={"severity": "kritik"}, headers=izleyici_basliklari
    )
    assert [uyari["severity"] for uyari in oneme_gore.json()] == ["kritik"]


def test_uyari_listesi_tokensiz_401(client: TestClient) -> None:
    assert client.get(f"{API}/alerts").status_code == 401


def test_uyari_detayi_ve_404(
    client: TestClient, izleyici_basliklari, hesap_olustur, db
) -> None:
    uyari = _uyari_ekle(db, hesap_olustur().id)
    yanit = client.get(f"{API}/alerts/{uyari.id}", headers=izleyici_basliklari)
    assert yanit.status_code == 200
    assert yanit.json()["status"] == "acik"
    assert client.get(f"{API}/alerts/999999", headers=izleyici_basliklari).status_code == 404


def test_analist_islemi_yeniden_analiz_edebilir(
    client: TestClient, analist_basliklari, hesap_olustur, islem_ekle
) -> None:
    hesap = hesap_olustur()
    islem_ekle(hesap, amount="100.00", dakika_once=10, location="Istanbul/TR")
    islem = islem_ekle(hesap, amount="100.00", dakika_once=0, location="Ankara/TR")

    yanit = client.post(f"{API}/alerts/analyze/{islem.id}", headers=analist_basliklari)
    assert yanit.status_code == 200
    govde = yanit.json()
    assert govde["transaction_id"] == islem.id
    assert govde["alert_count"] == 1
    assert govde["alerts"][0]["alert_type"] == "konum_uyusmazligi"
    assert govde["account_frozen"] is False


def test_izleyici_analiz_tetikleyemez(
    client: TestClient, izleyici_basliklari, hesap_olustur, islem_ekle
) -> None:
    islem = islem_ekle(hesap_olustur())
    yanit = client.post(f"{API}/alerts/analyze/{islem.id}", headers=izleyici_basliklari)
    assert yanit.status_code == 403


def test_olmayan_islemin_analizi_404(client: TestClient, analist_basliklari) -> None:
    yanit = client.post(f"{API}/alerts/analyze/999999", headers=analist_basliklari)
    assert yanit.status_code == 404


def test_uyum_gorevlisi_uyariyi_kapatir(
    client: TestClient, basliklar, hesap_olustur, db
) -> None:
    uyari = _uyari_ekle(db, hesap_olustur().id)
    yanit = client.patch(
        f"{API}/alerts/{uyari.id}",
        json={"status": "kapatildi"},
        headers=basliklar(UserRole.COMPLIANCE_OFFICER),
    )
    assert yanit.status_code == 200
    govde = yanit.json()
    assert govde["status"] == "kapatildi"
    # Kapatan kisi token'daki kullanici adindan yazilir
    assert govde["resolved_by"].startswith("compliance_officer")
    assert govde["resolved_at"] is not None


def test_izleyici_uyari_guncelleyemez(
    client: TestClient, izleyici_basliklari, hesap_olustur, db
) -> None:
    uyari = _uyari_ekle(db, hesap_olustur().id)
    yanit = client.patch(
        f"{API}/alerts/{uyari.id}", json={"status": "kapatildi"}, headers=izleyici_basliklari
    )
    assert yanit.status_code == 403


def test_gecersiz_uyari_durumu_reddedilir(
    client: TestClient, admin_basliklari, hesap_olustur, db
) -> None:
    uyari = _uyari_ekle(db, hesap_olustur().id)
    yanit = client.patch(
        f"{API}/alerts/{uyari.id}", json={"status": "bilinmeyen"}, headers=admin_basliklari
    )
    assert yanit.status_code == 422


def test_kapatilan_uyari_otomatik_dondurmeye_sayilmaz(
    client: TestClient, admin_basliklari, hesap_olustur, db
) -> None:
    """Uyari kapatilinca hesabin acik yuksek uyari sayaci duser."""
    from app.services import fraud_service

    hesap = hesap_olustur()
    uyari = _uyari_ekle(db, hesap.id)
    assert fraud_service.open_high_severity_count(db, hesap.id) == 1

    client.patch(
        f"{API}/alerts/{uyari.id}",
        json={"status": AlertStatus.YANLIS_ALARM.value},
        headers=admin_basliklari,
    )
    assert fraud_service.open_high_severity_count(db, hesap.id) == 0
