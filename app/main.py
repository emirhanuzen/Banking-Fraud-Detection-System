"""FastAPI uygulama giris noktasi."""
from fastapi import FastAPI

from app.core.config import settings
from app.routers import accounts

app = FastAPI(
    title=settings.PROJECT_NAME,
    description="Banka islemlerini toplayan, asenkron isleyen ve sahtecilik uyarilari ureten REST API.",
    version="0.1.0",
)


@app.get("/health", tags=["health"])
def health_check() -> dict[str, str]:
    """Servisin ayakta olup olmadigini bildirir."""
    return {"status": "ok", "service": settings.PROJECT_NAME}


@app.get("/", tags=["health"])
def root() -> dict[str, str]:
    return {"message": f"{settings.PROJECT_NAME} calisiyor", "docs": "/docs"}


app.include_router(accounts.router, prefix=settings.API_V1_PREFIX)
