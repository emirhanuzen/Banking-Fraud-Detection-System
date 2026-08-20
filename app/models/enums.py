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
