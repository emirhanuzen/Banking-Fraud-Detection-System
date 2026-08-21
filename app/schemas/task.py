"""Asenkron gorevler icin sema tanimlari."""
from typing import Any

from pydantic import BaseModel, Field


class TaskQueuedResponse(BaseModel):
    """Kuyruga birakilan gorevin kimligi."""

    task_id: str = Field(..., description="Durum sorgusu icin kullanilacak gorev kimligi.")
    accepted: int = Field(..., description="Kuyruga alinan kayit sayisi (CSV'de -1).")
    message: str
    status_url: str


class TaskStatusResponse(BaseModel):
    """Gorevin anlik durumu."""

    task_id: str
    state: str = Field(..., description="PENDING / STARTED / PROGRESS / SUCCESS / FAILURE")
    ready: bool
    successful: bool | None = None
    result: dict[str, Any] | None = None
    error: str | None = None
