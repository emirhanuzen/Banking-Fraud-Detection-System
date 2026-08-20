"""FastAPI router'lari."""
from app.routers.accounts import router as accounts_router  # noqa: F401

__all__ = ["accounts_router"]
