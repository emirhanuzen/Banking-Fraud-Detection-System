"""Uygulama genelinde kullanilan Enum tanimlari."""
import enum


class RiskLevel(str, enum.Enum):
    """Hesabin risk seviyesi."""

    DUSUK = "dusuk"
    ORTA = "orta"
    YUKSEK = "yuksek"


class AccountStatus(str, enum.Enum):
    """Hesabin durumu."""

    AKTIF = "aktif"
    DONDURULDU = "donduruldu"


class TransactionType(str, enum.Enum):
    """Islem tipi."""

    YATIRMA = "yatirma"
    CEKME = "cekme"
    TRANSFER = "transfer"


class TransactionStatus(str, enum.Enum):
    """Islemin degerlendirme durumu."""

    BEKLEMEDE = "beklemede"
    ONAYLANDI = "onaylandi"
    REDDEDILDI = "reddedildi"


class AlertType(str, enum.Enum):
    """Sahtecilik uyarisinin turu."""

    ANORMAL_TUTAR = "anormal_tutar"
    HIZ_ASIMI = "hiz_asimi"
    KONUM_UYUSMAZLIGI = "konum_uyusmazligi"


class AlertSeverity(str, enum.Enum):
    """Uyarinin onem derecesi."""

    DUSUK = "dusuk"
    ORTA = "orta"
    YUKSEK = "yuksek"
    KRITIK = "kritik"


class AlertStatus(str, enum.Enum):
    """Uyarinin inceleme durumu."""

    ACIK = "acik"
    INCELEMEDE = "incelemede"
    KAPATILDI = "kapatildi"
    YANLIS_ALARM = "yanlis_alarm"


class UserRole(str, enum.Enum):
    """Kullanici rolleri - yetkilendirme token payload'indaki role gore yapilir."""

    ADMIN = "admin"
    FRAUD_ANALYST = "fraud_analyst"
    COMPLIANCE_OFFICER = "compliance_officer"
    VIEWER = "viewer"
