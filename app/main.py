"""FastAPI uygulama giris noktasi."""
from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.core.exceptions import (
    AccountFrozenError,
    AccountNotFoundError,
    TransactionNotFoundError,
)
from app.routers import accounts, alerts, auth, tasks, transactions

app = FastAPI(
    title=settings.PROJECT_NAME,
    description="Banka islemlerini toplayan, asenkron isleyen ve sahtecilik uyarilari ureten REST API.",
    version="1.0.0",
    debug=settings.DEBUG,
)


@app.exception_handler(AccountNotFoundError)
def account_not_found_handler(request: Request, exc: AccountNotFoundError) -> JSONResponse:
    return JSONResponse(status_code=status.HTTP_404_NOT_FOUND, content={"detail": str(exc)})


@app.exception_handler(TransactionNotFoundError)
def transaction_not_found_handler(
    request: Request, exc: TransactionNotFoundError
) -> JSONResponse:
    return JSONResponse(status_code=status.HTTP_404_NOT_FOUND, content={"detail": str(exc)})


@app.exception_handler(AccountFrozenError)
def account_frozen_handler(request: Request, exc: AccountFrozenError) -> JSONResponse:
    return JSONResponse(status_code=status.HTTP_409_CONFLICT, content={"detail": str(exc)})


@app.get("/health", tags=["health"])
def health_check() -> dict[str, str]:
    """Servisin ayakta olup olmadigini bildirir."""
    return {"status": "ok", "service": settings.PROJECT_NAME}


@app.get("/", tags=["health"])
def root() -> dict[str, str]:
    return {"message": f"{settings.PROJECT_NAME} calisiyor", "docs": "/docs"}


app.include_router(auth.router, prefix=settings.API_V1_PREFIX)
app.include_router(accounts.router, prefix=settings.API_V1_PREFIX)
app.include_router(transactions.router, prefix=settings.API_V1_PREFIX)
app.include_router(alerts.router, prefix=settings.API_V1_PREFIX)
app.include_router(tasks.router, prefix=settings.API_V1_PREFIX)
