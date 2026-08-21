"""Uygulama ayarlari - ortam degiskenlerinden okunur."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    PROJECT_NAME: str = "Banking Fraud Detection System"
    API_V1_PREFIX: str = "/api/v1"

    # PostgreSQL
    POSTGRES_USER: str = "fraud_user"
    POSTGRES_PASSWORD: str  # zorunlu - .env dosyasindan gelir
    POSTGRES_DB: str = "fraud_db"
    POSTGRES_HOST: str = "postgres"
    POSTGRES_PORT: int = 5432

    # RabbitMQ
    RABBITMQ_DEFAULT_USER: str = "fraud_mq"
    RABBITMQ_DEFAULT_PASS: str  # zorunlu - .env dosyasindan gelir
    RABBITMQ_HOST: str = "rabbitmq"
    RABBITMQ_PORT: int = 5672

    # Guvenlik
    # Varsayilan deger BILEREK yok: eksikse uygulama acilista hata versin,
    # zayif bir anahtarla sessizce calismasin.
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    # Celery
    # Sonuclar PostgreSQL'de tutulur; boylece task durumu birden fazla kez sorgulanabilir.
    CELERY_RESULT_BACKEND_OVERRIDE: str | None = None
    UPLOAD_DIR: str = "uploads"
    CSV_CHUNK_SIZE: int = 5000

    # Sahtecilik kurallari - esikler ortam degiskeniyle degistirilebilsin diye burada
    # Gecmis ortalamanin kac katindan itibaren tutar anormal sayilir
    FRAUD_AMOUNT_MULTIPLIER: float = 3.0
    # Ortalamanin anlamli olmasi icin gereken en az gecmis islem sayisi
    FRAUD_AMOUNT_MIN_HISTORY: int = 5
    # Hiz kontrolu: kac dakikada kac islemden fazlasi supheli
    FRAUD_VELOCITY_WINDOW_MINUTES: int = 5
    FRAUD_VELOCITY_MAX_COUNT: int = 5
    # Farkli konumdan islem kontrolu icin bakilan gecmis penceresi
    FRAUD_LOCATION_WINDOW_MINUTES: int = 60
    # Bu sayidan fazla acik yuksek/kritik uyari biriken hesap otomatik dondurulur
    FRAUD_AUTO_FREEZE_THRESHOLD: int = 3

    # Test/gelistirme icin dogrudan verilebilir
    DATABASE_URL_OVERRIDE: str | None = None

    @property
    def DATABASE_URL(self) -> str:
        if self.DATABASE_URL_OVERRIDE:
            return self.DATABASE_URL_OVERRIDE
        return (
            f"postgresql+psycopg2://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    @property
    def RESULT_BACKEND(self) -> str:
        if self.CELERY_RESULT_BACKEND_OVERRIDE:
            return self.CELERY_RESULT_BACKEND_OVERRIDE
        return f"db+{self.DATABASE_URL}"

    @property
    def BROKER_URL(self) -> str:
        return (
            f"amqp://{self.RABBITMQ_DEFAULT_USER}:{self.RABBITMQ_DEFAULT_PASS}"
            f"@{self.RABBITMQ_HOST}:{self.RABBITMQ_PORT}//"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
