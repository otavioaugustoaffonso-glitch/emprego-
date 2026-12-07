"""Despacho de pesquisas para Celery ou para o agendador embutido, conforme TASK_MODE."""
from app.core.config import settings


def enqueue_search(user_id: int, search_profile_id: int | None, trigger: str = "manual", overrides: dict | None = None) -> str:
    if settings.task_mode == "celery":
        from app.worker.tasks import run_search_task

        run_search_task.delay(user_id, search_profile_id, trigger, overrides)
        return "celery"
    if settings.task_mode == "inline":
        from app.db.session import SessionLocal
        from app.services.runner import run_search

        with SessionLocal() as db:
            run_search(db, user_id, search_profile_id, trigger=trigger, overrides=overrides)
        return "inline"
    from app.worker.embedded import submit_search

    submit_search(user_id, search_profile_id, trigger, overrides)
    return "embedded"
