"""Uygulama ayarlari - tek kaynak: Pydantic Settings.

Butun ayarlar .env dosyasindan (ve ortam degiskenlerinden) TIP KONTROLU ile
okunur. Projede hicbir yerde os.environ'a dogrudan erisilmez; her modul
buradaki `settings` nesnesini kullanir.

Zorunlu alanlarin (SECRET_KEY, POSTGRES_* gibi) bilerek varsayilan degeri
yoktur: eksik birakilirlarsa uygulama sessizce zayif bir yapilandirmayla
calismaz, ACILISTA anlasilir bir hata verip durur.
"""
from functools import lru_cache
from urllib.parse import quote_plus

from pydantic import Field, SecretStr, ValidationError, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# .env.example icindeki ornek degerler; kopyalanip oldugu gibi birakilirsa
# uygulamanin acilmasina izin verilmez.
_PLACEHOLDER_PREFIXES = ("buraya-", "degistir", "changeme")

_SUPPORTED_ALGORITHMS = frozenset({"HS256", "HS384", "HS512"})


class ConfigurationError(RuntimeError):
    """Zorunlu ayarlar eksik veya gecersiz - uygulama baslatilamaz."""


class Settings(BaseSettings):
    """Ortam degiskenlerinden okunan, tip guvenli uygulama ayarlari."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # --- Genel -----------------------------------------------------------
    PROJECT_NAME: str = "Banking Fraud Detection System"
    API_V1_PREFIX: str = "/api/v1"
    # Acikken SQL sorgulari loglanir; uretimde kapali kalmali.
    DEBUG: bool = False

    # --- PostgreSQL (zorunlu) --------------------------------------------
    POSTGRES_USER: str = Field(..., min_length=1)
    POSTGRES_PASSWORD: SecretStr
    POSTGRES_DB: str = Field(..., min_length=1)
    POSTGRES_HOST: str = "postgres"
    POSTGRES_PORT: int = Field(default=5432, ge=1, le=65535)
    # Verilirse parcalardan uretilen adresin yerine gecer (harici veritabani vb.).
    DATABASE_URL: str | None = None
    # pytest'in kullandigi ayri veritabani; bos birakilirsa "<POSTGRES_DB>_test".
    TEST_DATABASE_URL: str | None = None

    # --- RabbitMQ (zorunlu) ----------------------------------------------
    RABBITMQ_DEFAULT_USER: str = Field(..., min_length=1)
    RABBITMQ_DEFAULT_PASS: SecretStr
    RABBITMQ_HOST: str = "rabbitmq"
    RABBITMQ_PORT: int = Field(default=5672, ge=1, le=65535)
    # Verilirse parcalardan uretilen broker adresinin yerine gecer.
    RABBITMQ_URL: str | None = None

    # --- Guvenlik (zorunlu) ----------------------------------------------
    # Varsayilan deger BILEREK yok; eksikse uygulama acilista hata verir.
    SECRET_KEY: SecretStr
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=60, ge=1, le=60 * 24 * 7)

    # --- Celery ----------------------------------------------------------
    # Sonuclar PostgreSQL'de tutulur; boylece gorev durumu tekrar tekrar sorgulanabilir.
    CELERY_RESULT_BACKEND: str | None = None

    # --- Toplu yukleme ---------------------------------------------------
    UPLOAD_DIR: str = "uploads"
    CSV_CHUNK_SIZE: int = Field(default=5000, ge=100, le=100_000)

    # --- Sahtecilik kural esikleri ---------------------------------------
    # Gecmis ortalamanin kac katindan itibaren tutar anormal sayilir
    FRAUD_AMOUNT_MULTIPLIER: float = Field(default=3.0, gt=1.0)
    # Ortalamanin anlamli olmasi icin gereken en az gecmis islem sayisi
    FRAUD_AMOUNT_MIN_HISTORY: int = Field(default=5, ge=1)
    # Hiz kontrolu: kac dakikada kac islemden fazlasi supheli
    FRAUD_VELOCITY_WINDOW_MINUTES: int = Field(default=5, ge=1)
    FRAUD_VELOCITY_MAX_COUNT: int = Field(default=5, ge=1)
    # Farkli konumdan islem kontrolu icin bakilan gecmis penceresi
    FRAUD_LOCATION_WINDOW_MINUTES: int = Field(default=60, ge=1)
    # Bu sayidan fazla acik yuksek/kritik uyari biriken hesap otomatik dondurulur
    FRAUD_AUTO_FREEZE_THRESHOLD: int = Field(default=3, ge=1)

    # --- Dogrulamalar ----------------------------------------------------
    @field_validator("SECRET_KEY")
    @classmethod
    def _validate_secret_key(cls, value: SecretStr) -> SecretStr:
        raw = value.get_secret_value()
        if len(raw) < 32:
            raise ValueError(
                "en az 32 karakter olmali (uretmek icin: "
                "python -c \"import secrets; print(secrets.token_urlsafe(48))\")"
            )
        if raw.lower().startswith(_PLACEHOLDER_PREFIXES):
            raise ValueError(".env.example icindeki ornek deger degistirilmemis")
        return value

    @field_validator("POSTGRES_PASSWORD", "RABBITMQ_DEFAULT_PASS")
    @classmethod
    def _validate_passwords(cls, value: SecretStr) -> SecretStr:
        raw = value.get_secret_value()
        if not raw:
            raise ValueError("bos birakilamaz")
        if raw.lower().startswith(_PLACEHOLDER_PREFIXES):
            raise ValueError(".env.example icindeki ornek deger degistirilmemis")
        return value

    @field_validator("ALGORITHM")
    @classmethod
    def _validate_algorithm(cls, value: str) -> str:
        if value not in _SUPPORTED_ALGORITHMS:
            raise ValueError(
                "desteklenmiyor; sunlardan biri olmali: "
                + ", ".join(sorted(_SUPPORTED_ALGORITHMS))
            )
        return value

    @field_validator("API_V1_PREFIX")
    @classmethod
    def _validate_prefix(cls, value: str) -> str:
        if not value.startswith("/"):
            raise ValueError("'/' ile baslamali")
        return value.rstrip("/")

    @model_validator(mode="after")
    def _build_urls(self) -> "Settings":
        """Verilmeyen baglanti adreslerini parcalardan uretir.

        Boylece uygulamanin geri kalani her zaman hazir bir DATABASE_URL /
        RABBITMQ_URL gorur; parolalar adreste URL-guvenli hale getirilir.
        """
        if not self.DATABASE_URL:
            parola = quote_plus(self.POSTGRES_PASSWORD.get_secret_value())
            self.DATABASE_URL = (
                f"postgresql+psycopg2://{quote_plus(self.POSTGRES_USER)}:{parola}"
                f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
            )
        if not self.RABBITMQ_URL:
            parola = quote_plus(self.RABBITMQ_DEFAULT_PASS.get_secret_value())
            self.RABBITMQ_URL = (
                f"amqp://{quote_plus(self.RABBITMQ_DEFAULT_USER)}:{parola}"
                f"@{self.RABBITMQ_HOST}:{self.RABBITMQ_PORT}//"
            )
        if not self.CELERY_RESULT_BACKEND:
            self.CELERY_RESULT_BACKEND = f"db+{self.DATABASE_URL}"
        return self

    # --- Kolaylik --------------------------------------------------------
    @property
    def jwt_secret(self) -> str:
        """JWT imzalamada kullanilan anahtarin duz metin hali."""
        return self.SECRET_KEY.get_secret_value()

    @property
    def database_url(self) -> str:
        """Her zaman dolu olan veritabani adresi (model_validator doldurur)."""
        assert self.DATABASE_URL is not None  # noqa: S101 - _build_urls garanti eder
        return self.DATABASE_URL

    @property
    def broker_url(self) -> str:
        """Her zaman dolu olan RabbitMQ adresi (model_validator doldurur)."""
        assert self.RABBITMQ_URL is not None  # noqa: S101 - _build_urls garanti eder
        return self.RABBITMQ_URL

    @property
    def result_backend(self) -> str:
        """Celery sonuc deposu adresi."""
        assert self.CELERY_RESULT_BACKEND is not None  # noqa: S101
        return self.CELERY_RESULT_BACKEND


def _format_validation_error(exc: ValidationError) -> str:
    """Pydantic hatasini, hangi ayarin neden gecersiz oldugunu soyleyen metne cevirir."""
    satirlar = []
    for error in exc.errors():
        alan = ".".join(str(item) for item in error["loc"]) or "(bilinmeyen alan)"
        if error["type"] == "missing":
            satirlar.append(f"  - {alan}: zorunlu ayar eksik")
        else:
            # Pydantic'in "Value error, " onekini atip sade mesaji birakiyoruz.
            mesaj = error["msg"].replace("Value error, ", "")
            satirlar.append(f"  - {alan}: {mesaj}")
    return (
        "Uygulama ayarlari okunamadi. Asagidaki ayarlari .env dosyasinda duzeltin:\n"
        + "\n".join(satirlar)
        + "\n(Ornek icin .env.example dosyasina bakin.)"
    )


@lru_cache
def get_settings() -> Settings:
    """Ayarlari bir kez okur ve onbellekler."""
    try:
        return Settings()
    except ValidationError as exc:
        # Uzun Pydantic yigini yerine ne yapilmasi gerektigini gosteren mesaj.
        raise ConfigurationError(_format_validation_error(exc)) from exc


settings = get_settings()
