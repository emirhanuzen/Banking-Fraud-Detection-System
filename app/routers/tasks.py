"""Asenkron gorevlerin durumunu sorgulayan endpoint."""
import logging

from celery.result import AsyncResult
from fastapi import APIRouter, HTTPException, status

from app.core.dependencies import FraudTeamUser
from app.schemas.task import TaskStatusResponse
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.get("/{task_id}", response_model=TaskStatusResponse)
def get_task_status(task_id: str, current_user: FraudTeamUser) -> TaskStatusResponse:
    """Toplu yukleme gorevinin durumunu ve sonucunu doner.

    Bilinmeyen bir kimlik icin Celery "PENDING" doner; bu yuzden 404 uretmek
    yerine durum oldugu gibi aktarilir.
    """
    try:
        async_result = AsyncResult(task_id, app=celery_app)
        state = async_result.state
        ready = async_result.ready()
        value = async_result.result
    except Exception as exc:  # noqa: BLE001 - sonuc deposuna ulasilamiyor olabilir
        logger.exception("Gorev durumu okunamadi: %s", task_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Gorev durumu su an sorgulanamiyor, sonuc deposuna ulasilamadi.",
        ) from exc

    response = TaskStatusResponse(task_id=task_id, state=state, ready=ready)

    if state == "FAILURE":
        response.successful = False
        response.error = str(value)
    elif state in ("SUCCESS", "PROGRESS"):
        response.successful = state == "SUCCESS"
        response.result = value if isinstance(value, dict) else {"value": value}

    return response
