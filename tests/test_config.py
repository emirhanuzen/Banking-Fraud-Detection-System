"""Ayar katmani (Pydantic Settings) birim testleri."""
import pytest
from pydantic import ValidationError

from app.core.config import ConfigurationError, Settings, _format_validation_error, get_settings

# Testlerde kullanilan gecerli ornek degerler
GECERLI = {
    "POSTGRES_USER": "test_user",
    "POSTGRES_PASSWORD": "test-parola-123",
    "POSTGRES_DB": "test_db",
    "RABBITMQ_DEFAULT_USER": "test_mq",
    "RABBITMQ_DEFAULT_PASS": "test-mq-parola",
    "SECRET_KEY": "x" * 48,
}

ZORUNLU_ALANLAR = tuple(GECERLI)


def ayarlar(**degisiklikler) -> Settings:
    """Ortam degiskenlerinden bagimsiz, elle beslenen Settings nesnesi."""
    veri = {**GECERLI, **degisiklikler}
    return Settings(_env_file=None, **veri)


def test_gecerli_degerlerle_ayarlar_okunur() -> None:
    s = ayarlar()
    assert s.ALGORITHM == "HS256"
    assert s.CSV_CHUNK_SIZE == 5000
    assert s.jwt_secret == "x" * 48


@pytest.mark.parametrize("alan", ZORUNLU_ALANLAR)
def test_zorunlu_alan_eksikse_hata_verir(alan: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Varsayilani olmayan alanlar eksikse Settings olusturulamaz."""
    # Ortam degiskeni bosluk doldurmasin diye once temizlenir.
    monkeypatch.delenv(alan, raising=False)
    veri = {anahtar: deger for anahtar, deger in GECERLI.items() if anahtar != alan}
    with pytest.raises(ValidationError) as hata:
        Settings(_env_file=None, **veri)
    assert any(item["loc"] == (alan,) for item in hata.value.errors())


def test_eksik_alan_mesaji_okunabilir(monkeypatch: pytest.MonkeyPatch) -> None:
    """Hata mesaji hangi ayarin eksik oldugunu ve nereye bakilacagini soyler."""
    monkeypatch.delenv("SECRET_KEY", raising=False)
    veri = {anahtar: deger for anahtar, deger in GECERLI.items() if anahtar != "SECRET_KEY"}
    with pytest.raises(ValidationError) as hata:
        Settings(_env_file=None, **veri)

    mesaj = _format_validation_error(hata.value)
    assert "SECRET_KEY: zorunlu ayar eksik" in mesaj
    assert ".env.example" in mesaj


def test_kisa_secret_key_reddedilir() -> None:
    with pytest.raises(ValidationError) as hata:
        ayarlar(SECRET_KEY="kisa")
    assert "en az 32 karakter" in str(hata.value)


def test_ornek_dosyadaki_placeholder_parola_reddedilir() -> None:
    with pytest.raises(ValidationError) as hata:
        ayarlar(POSTGRES_PASSWORD="buraya-guclu-bir-parola-yazin")
    assert "ornek deger" in str(hata.value)


def test_desteklenmeyen_algoritma_reddedilir() -> None:
    with pytest.raises(ValidationError):
        ayarlar(ALGORITHM="RS256")


def test_degerler_tipe_cevrilir() -> None:
    """Ortamdan metin olarak gelen degerler int/bool'a cevrilir."""
    s = ayarlar(POSTGRES_PORT="5433", DEBUG="true", CSV_CHUNK_SIZE="1000")
    assert s.POSTGRES_PORT == 5433
    assert s.DEBUG is True
    assert s.CSV_CHUNK_SIZE == 1000


def test_sinir_disi_deger_reddedilir() -> None:
    with pytest.raises(ValidationError):
        ayarlar(CSV_CHUNK_SIZE=10)
    with pytest.raises(ValidationError):
        ayarlar(ACCESS_TOKEN_EXPIRE_MINUTES=0)


def test_baglanti_adresleri_parcalardan_uretilir() -> None:
    s = ayarlar(POSTGRES_HOST="db", POSTGRES_PORT=5432, RABBITMQ_HOST="mq")
    assert s.database_url == (
        "postgresql+psycopg2://test_user:test-parola-123@db:5432/test_db"
    )
    assert s.broker_url == "amqp://test_mq:test-mq-parola@mq:5672//"
    assert s.result_backend == f"db+{s.database_url}"


def test_ozel_karakterli_parola_url_kodlanir() -> None:
    """Parolada @ / : gibi karakterler varsa adres bozulmamali."""
    s = ayarlar(POSTGRES_PASSWORD="p@ro:la/1")
    assert "p%40ro%3Ala%2F1" in s.database_url
    # Sunucu adi parolanin icindeki '@' yuzunden kaymamali
    assert s.database_url.endswith("@postgres:5432/test_db")


def test_verilen_database_url_oncelikli() -> None:
    s = ayarlar(DATABASE_URL="postgresql+psycopg2://a:b@harici:5432/baska")
    assert s.database_url == "postgresql+psycopg2://a:b@harici:5432/baska"


def test_gizli_alanlar_metne_sizmaz() -> None:
    """SecretStr sayesinde loglarda/temsillerde anahtar goruntulenmez."""
    s = ayarlar()
    assert s.jwt_secret not in repr(s)
    assert str(s.SECRET_KEY) == "**********"


def test_api_prefix_slash_ile_baslamali() -> None:
    with pytest.raises(ValidationError):
        ayarlar(API_V1_PREFIX="api/v1")
    assert ayarlar(API_V1_PREFIX="/api/v2/").API_V1_PREFIX == "/api/v2"


def test_get_settings_onbelleklenir() -> None:
    assert get_settings() is get_settings()


def test_configuration_error_runtime_error_turevi() -> None:
    assert issubclass(ConfigurationError, RuntimeError)
