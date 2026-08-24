"""Sahtecilik kural motoru birim/entegrasyon testleri.

Kurallar dogrudan servis katmaninda calistirilir; HTTP ve Celery devrede
degildir. Esikler ayarlardan okundugu icin testler de ayarlara bakar.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.enums import (
    AccountStatus,
    AlertSeverity,
    AlertStatus,
    AlertType,
    RiskLevel,
)
from app.models.fraud_alert import FraudAlert
from app.services import fraud_service


def _uyari_ekle(
    db: Session,
    account_id: int,
    severity: AlertSeverity = AlertSeverity.YUKSEK,
    status: AlertStatus = AlertStatus.ACIK,
) -> FraudAlert:
    alert = FraudAlert(
        account_id=account_id,
        alert_type=AlertType.ANORMAL_TUTAR,
        severity=severity,
        status=status,
        description="test uyarisi",
    )
    db.add(alert)
    db.commit()
    db.refresh(alert)
    return alert


# --- Kural 1: anormal tutar --------------------------------------------------


def test_ortalamanin_cok_ustundeki_tutar_uyari_uretir(
    db: Session, hesap_olustur, islem_ekle
) -> None:
    hesap = hesap_olustur()
    for dakika in (120, 110, 100, 90, 80):
        islem_ekle(hesap, amount="100.00", dakika_once=dakika)

    # Ortalama 100 -> esik 300; 400 esigin ustunde ama iki katinin altinda.
    islem = islem_ekle(hesap, amount="400.00", dakika_once=0)
    uyarilar = fraud_service.evaluate_transaction(db, islem)

    assert [uyari.alert_type for uyari in uyarilar] == [AlertType.ANORMAL_TUTAR]
    uyari = uyarilar[0]
    assert uyari.severity is AlertSeverity.YUKSEK
    assert uyari.observed_value == Decimal("400.00")
    assert uyari.threshold_value == Decimal("300.00")
    assert uyari.status is AlertStatus.ACIK


def test_esigin_iki_kati_kritik_sayilir(db: Session, hesap_olustur, islem_ekle) -> None:
    hesap = hesap_olustur()
    for dakika in (120, 110, 100, 90, 80):
        islem_ekle(hesap, amount="100.00", dakika_once=dakika)

    islem = islem_ekle(hesap, amount="900.00", dakika_once=0)
    uyarilar = fraud_service.evaluate_transaction(db, islem)
    assert uyarilar[0].severity is AlertSeverity.KRITIK


def test_yetersiz_gecmiste_tutar_kurali_calismaz(
    db: Session, hesap_olustur, islem_ekle
) -> None:
    """Yeni hesaplarda ortalama guvenilir degildir; kural sessiz kalir."""
    hesap = hesap_olustur()
    for dakika in (120, 110, 100):
        islem_ekle(hesap, amount="100.00", dakika_once=dakika)

    islem = islem_ekle(hesap, amount="5000.00", dakika_once=0)
    assert fraud_service.evaluate_transaction(db, islem) == []


def test_esigin_altindaki_tutar_uyari_uretmez(
    db: Session, hesap_olustur, islem_ekle
) -> None:
    hesap = hesap_olustur()
    for dakika in (120, 110, 100, 90, 80):
        islem_ekle(hesap, amount="100.00", dakika_once=dakika)

    islem = islem_ekle(hesap, amount="250.00", dakika_once=0)
    assert fraud_service.evaluate_transaction(db, islem) == []


# --- Kural 2: hiz asimi ------------------------------------------------------


def test_kisa_surede_cok_islem_hiz_uyarisi_uretir(
    db: Session, hesap_olustur, islem_ekle
) -> None:
    hesap = hesap_olustur()
    # Pencere icinde izin verilen sayidan fazla islem
    for _ in range(settings.FRAUD_VELOCITY_MAX_COUNT):
        islem_ekle(hesap, amount="100.00", dakika_once=1)

    islem = islem_ekle(hesap, amount="100.00", dakika_once=0)
    uyarilar = fraud_service.evaluate_transaction(db, islem)

    assert [uyari.alert_type for uyari in uyarilar] == [AlertType.HIZ_ASIMI]
    assert uyarilar[0].observed_value == Decimal(settings.FRAUD_VELOCITY_MAX_COUNT + 1)
    assert uyarilar[0].threshold_value == Decimal(settings.FRAUD_VELOCITY_MAX_COUNT)


def test_pencere_disindaki_islemler_hiz_kuralina_sayilmaz(
    db: Session, hesap_olustur, islem_ekle
) -> None:
    hesap = hesap_olustur()
    disarida = settings.FRAUD_VELOCITY_WINDOW_MINUTES + 10
    for _ in range(settings.FRAUD_VELOCITY_MAX_COUNT + 3):
        islem_ekle(hesap, amount="100.00", dakika_once=disarida)

    islem = islem_ekle(hesap, amount="100.00", dakika_once=0)
    turler = [uyari.alert_type for uyari in fraud_service.evaluate_transaction(db, islem)]
    assert AlertType.HIZ_ASIMI not in turler


# --- Kural 3: konum uyusmazligi ----------------------------------------------


def test_farkli_konumdan_islem_uyari_uretir(
    db: Session, hesap_olustur, islem_ekle
) -> None:
    hesap = hesap_olustur()
    islem_ekle(hesap, amount="100.00", dakika_once=10, location="Istanbul/TR")

    islem = islem_ekle(hesap, amount="100.00", dakika_once=0, location="Ankara/TR")
    uyarilar = fraud_service.evaluate_transaction(db, islem)

    assert [uyari.alert_type for uyari in uyarilar] == [AlertType.KONUM_UYUSMAZLIGI]
    assert "Istanbul/TR" in uyarilar[0].description
    assert "Ankara/TR" in uyarilar[0].description


def test_ayni_konumdan_islem_uyari_uretmez(
    db: Session, hesap_olustur, islem_ekle
) -> None:
    hesap = hesap_olustur()
    islem_ekle(hesap, amount="100.00", dakika_once=10, location="Istanbul/TR")
    islem = islem_ekle(hesap, amount="100.00", dakika_once=0, location="Istanbul/TR")
    assert fraud_service.evaluate_transaction(db, islem) == []


def test_konumu_olmayan_islem_konum_kuralini_tetiklemez(
    db: Session, hesap_olustur, islem_ekle
) -> None:
    hesap = hesap_olustur()
    islem_ekle(hesap, amount="100.00", dakika_once=10, location="Istanbul/TR")
    islem = islem_ekle(hesap, amount="100.00", dakika_once=0, location=None)
    assert fraud_service.evaluate_transaction(db, islem) == []


def test_eski_konum_penceresi_disinda_kalirsa_uyari_uretilmez(
    db: Session, hesap_olustur, islem_ekle
) -> None:
    hesap = hesap_olustur()
    disarida = settings.FRAUD_LOCATION_WINDOW_MINUTES + 30
    islem_ekle(hesap, amount="100.00", dakika_once=disarida, location="Istanbul/TR")
    islem = islem_ekle(hesap, amount="100.00", dakika_once=0, location="Ankara/TR")
    assert fraud_service.evaluate_transaction(db, islem) == []


def test_birden_fazla_kural_ayni_anda_tetiklenebilir(
    db: Session, hesap_olustur, islem_ekle
) -> None:
    hesap = hesap_olustur()
    for _ in range(settings.FRAUD_VELOCITY_MAX_COUNT):
        islem_ekle(hesap, amount="100.00", dakika_once=1, location="Istanbul/TR")

    islem = islem_ekle(hesap, amount="900.00", dakika_once=0, location="Ankara/TR")
    turler = {uyari.alert_type for uyari in fraud_service.evaluate_transaction(db, islem)}
    assert turler == {AlertType.ANORMAL_TUTAR, AlertType.HIZ_ASIMI, AlertType.KONUM_UYUSMAZLIGI}


# --- Olay yayini -------------------------------------------------------------


def test_uyari_kaydedilince_olay_yayinlanir(
    db: Session, hesap_olustur, islem_ekle, sahte_kuyruk
) -> None:
    """Olay, uyari veritabanina YAZILDIKTAN sonra yayinlanir."""
    hesap = hesap_olustur()
    islem_ekle(hesap, amount="100.00", dakika_once=10, location="Istanbul/TR")
    islem = islem_ekle(hesap, amount="100.00", dakika_once=0, location="Ankara/TR")

    uyarilar = fraud_service.evaluate_transaction(db, islem)
    assert len(sahte_kuyruk["olaylar"]) == 1
    anahtar, veri = sahte_kuyruk["olaylar"][0]
    assert anahtar == "fraud.alert.created"
    assert veri["alert_id"] == uyarilar[0].id
    assert veri["account_number"] == hesap.account_number
    assert veri["severity"] == uyarilar[0].severity.value


def test_uyari_yoksa_olay_yayinlanmaz(
    db: Session, hesap_olustur, islem_ekle, sahte_kuyruk
) -> None:
    hesap = hesap_olustur()
    islem = islem_ekle(hesap, amount="100.00", dakika_once=0)
    assert fraud_service.evaluate_transaction(db, islem) == []
    assert sahte_kuyruk["olaylar"] == []


# --- Otomatik hesap dondurma -------------------------------------------------


def test_esigi_asan_acik_uyari_hesabi_dondurur(db: Session, hesap_olustur) -> None:
    hesap = hesap_olustur()
    for _ in range(settings.FRAUD_AUTO_FREEZE_THRESHOLD + 1):
        _uyari_ekle(db, hesap.id, severity=AlertSeverity.YUKSEK)

    assert fraud_service.apply_auto_freeze(db, hesap) is True
    assert hesap.status is AccountStatus.DONDURULDU
    assert hesap.risk_level is RiskLevel.YUKSEK


def test_esik_altinda_hesap_dondurulmaz(db: Session, hesap_olustur) -> None:
    hesap = hesap_olustur()
    for _ in range(settings.FRAUD_AUTO_FREEZE_THRESHOLD):
        _uyari_ekle(db, hesap.id, severity=AlertSeverity.KRITIK)

    assert fraud_service.apply_auto_freeze(db, hesap) is False
    assert hesap.status is AccountStatus.AKTIF


def test_kapatilmis_ve_dusuk_onemli_uyarilar_sayilmaz(db: Session, hesap_olustur) -> None:
    hesap = hesap_olustur()
    for _ in range(5):
        _uyari_ekle(db, hesap.id, severity=AlertSeverity.DUSUK)
    for _ in range(5):
        _uyari_ekle(db, hesap.id, severity=AlertSeverity.KRITIK, status=AlertStatus.KAPATILDI)

    assert fraud_service.open_high_severity_count(db, hesap.id) == 0
    assert fraud_service.apply_auto_freeze(db, hesap) is False


def test_zaten_donmus_hesap_tekrar_dondurulmaz(db: Session, hesap_olustur) -> None:
    hesap = hesap_olustur(status=AccountStatus.DONDURULDU)
    for _ in range(settings.FRAUD_AUTO_FREEZE_THRESHOLD + 2):
        _uyari_ekle(db, hesap.id)
    assert fraud_service.apply_auto_freeze(db, hesap) is False


def test_analiz_biriken_uyarilarla_hesabi_dondurur(
    db: Session, hesap_olustur, islem_ekle
) -> None:
    """Uctan uca: kural uyari uretir, esik asilir, hesap otomatik donar."""
    hesap = hesap_olustur()
    # Esige yaklasan gecmis uyarilar
    for _ in range(settings.FRAUD_AUTO_FREEZE_THRESHOLD):
        _uyari_ekle(db, hesap.id, severity=AlertSeverity.YUKSEK)

    islem_ekle(hesap, amount="100.00", dakika_once=10, location="Istanbul/TR")
    islem = islem_ekle(hesap, amount="100.00", dakika_once=0, location="Ankara/TR")

    uyarilar, donduruldu = fraud_service.analyze_transaction(db, islem)
    assert len(uyarilar) == 1
    assert donduruldu is True
    assert hesap.status is AccountStatus.DONDURULDU


# --- Uyari yonetimi ----------------------------------------------------------


def test_uyari_kapatilinca_kim_kapattigi_yazilir(db: Session, hesap_olustur) -> None:
    from app.schemas.fraud_alert import FraudAlertUpdate

    hesap = hesap_olustur()
    uyari = _uyari_ekle(db, hesap.id)
    once = datetime.now(timezone.utc) - timedelta(seconds=5)

    guncel = fraud_service.update_alert(
        db, uyari, FraudAlertUpdate(status=AlertStatus.KAPATILDI), resolved_by="emirhan"
    )
    assert guncel.status is AlertStatus.KAPATILDI
    assert guncel.resolved_by == "emirhan"
    assert guncel.resolved_at is not None and guncel.resolved_at > once


def test_uyari_tekrar_acilinca_cozum_bilgisi_temizlenir(
    db: Session, hesap_olustur
) -> None:
    from app.schemas.fraud_alert import FraudAlertUpdate

    hesap = hesap_olustur()
    uyari = _uyari_ekle(db, hesap.id)
    fraud_service.update_alert(
        db, uyari, FraudAlertUpdate(status=AlertStatus.KAPATILDI), resolved_by="emirhan"
    )
    guncel = fraud_service.update_alert(
        db, uyari, FraudAlertUpdate(status=AlertStatus.INCELEMEDE), resolved_by="emirhan"
    )
    assert guncel.resolved_at is None
    assert guncel.resolved_by is None
