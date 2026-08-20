"""FastAPI router'lari."""
from app.routers.accounts import router as accounts_router  # noqa: F401
from app.routers.transactions import router as transactions_router  # noqa: F401

__all__ = ["accounts_router", "transactions_router"]
