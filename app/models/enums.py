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
