"""Agendador embutido (TASK_MODE=embedded): roda dentro do processo da API, sem Redis/Celery.

Útil para uso pessoal sem Docker. Em produção prefira TASK_MODE=celery.
"""
from __future__ import annotations

import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from app.core.config import settings
from app.db.session import SessionLocal

log = logging.getLogger(__name__)
_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="jf-search")
_running: set[tuple[int, int | None]] = set()
_lock = threading.Lock()
_stop = threading.Event()


def submit_search(user_id: int, search_profile_id: int | None, trigger: str, overrides: dict | None = None) -> bool:
    key = (user_id, search_profile_id)
    with _lock:
        if key in _running and search_profile_id is not None:
            return False
        _running.add(key)

    def job():
        from app.services.runner import run_search

        try:
            with SessionLocal() as db:
                run_search(db, user_id, search_profile_id, trigger=trigger, overrides=overrides)
        except Exception:
            log.exception("Falha na pesquisa embutida")
        finally:
            with _lock:
                _running.discard(key)

    _executor.submit(job)
    return True


def _loop() -> None:
    from app.models import SearchProfile
    from app.services.link_checker import check_links
    from app.services.notifier import send_reminders
    from app.services.scheduler import claim_due_profiles

    last_links = last_reminders = 0.0
    while not _stop.wait(settings.scheduler_tick_seconds):
        try:
            with SessionLocal() as db:
                for sp_id in claim_due_profiles(db):
                    sp = db.get(SearchProfile, sp_id)
                    submit_search(sp.user_id, sp.id, "scheduled")
                now = time.time()
                if now - last_reminders > 900:
                    send_reminders(db)
                    last_reminders = now
                if now - last_links > 3 * 3600:
                    check_links(db)
                    last_links = now
        except Exception:
            log.exception("Erro no agendador embutido (%s)", datetime.now(timezone.utc).isoformat())


def start() -> None:
    threading.Thread(target=_loop, name="jf-scheduler", daemon=True).start()
    log.info("Agendador embutido iniciado (tick %ss)", settings.scheduler_tick_seconds)


def stop() -> None:
    _stop.set()
