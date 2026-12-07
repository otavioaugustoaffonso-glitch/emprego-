import logging

from app.core.logging import setup_logging
from app.db.session import SessionLocal
from app.worker.celery_app import celery_app

setup_logging()
log = logging.getLogger(__name__)


def _lock(name: str, ttl: int):
    """Trava distribuída simples (Redis) para não executar o mesmo perfil em paralelo."""
    try:
        import redis

        from app.core.config import settings

        client = redis.Redis.from_url(settings.redis_url)
        return client.lock(f"jflock:{name}", timeout=ttl, blocking=False)
    except Exception:
        return None


@celery_app.task(name="app.worker.tasks.run_search_task", bind=True, max_retries=1)
def run_search_task(self, user_id: int, search_profile_id: int | None = None, trigger: str = "scheduled", overrides: dict | None = None):
    from app.services.runner import run_search

    lock = _lock(f"search:{user_id}:{search_profile_id}", 60 * 20)
    if lock is not None and not lock.acquire(blocking=False):
        log.info("Pesquisa %s/%s já em execução; ignorando", user_id, search_profile_id)
        return {"skipped": True}
    try:
        with SessionLocal() as db:
            history = run_search(db, user_id, search_profile_id, trigger=trigger, overrides=overrides)
            return {"history_id": history.id, "status": history.status, "new": history.total_new}
    finally:
        if lock is not None:
            try:
                lock.release()
            except Exception:
                pass


@celery_app.task(name="app.worker.tasks.dispatch_due_searches")
def dispatch_due_searches():
    from app.models import SearchProfile
    from app.services.scheduler import claim_due_profiles

    with SessionLocal() as db:
        ids = claim_due_profiles(db)
        for sp_id in ids:
            sp = db.get(SearchProfile, sp_id)
            run_search_task.delay(sp.user_id, sp.id, "scheduled")
    return {"dispatched": len(ids)}


@celery_app.task(name="app.worker.tasks.check_links_task")
def check_links_task():
    from app.services.link_checker import check_links

    with SessionLocal() as db:
        return check_links(db)


@celery_app.task(name="app.worker.tasks.send_reminders_task")
def send_reminders_task():
    from app.services.notifier import send_reminders

    with SessionLocal() as db:
        return {"sent": send_reminders(db)}


@celery_app.task(name="app.worker.tasks.weekly_report_task")
def weekly_report_task():
    from app.services.reports import send_weekly_reports

    with SessionLocal() as db:
        return {"sent": send_weekly_reports(db)}
