"""Tarefas periódicas acionadas de fora (modo serverless / Vercel).

No Vercel não há processo rodando o tempo todo. Um agendador externo (pg_cron + pg_net no
Supabase, ou o Cron do Vercel) chama estes endereços com "Authorization: Bearer <CRON_SECRET>".
"""
import hmac
import logging

from fastapi import APIRouter, Header, HTTPException

from app.core.config import settings
from app.db.session import SessionLocal

router = APIRouter(prefix="/api/cron", tags=["agendamento"])
log = logging.getLogger(__name__)
TASKS = ("searches", "reminders", "links", "weekly")


def _check(authorization: str | None) -> None:
    if not settings.cron_secret:
        raise HTTPException(503, "CRON_SECRET não configurado no servidor.")
    expected = f"Bearer {settings.cron_secret}"
    if not authorization or not hmac.compare_digest(authorization, expected):
        raise HTTPException(401, "Não autorizado")


@router.api_route("/{task}", methods=["GET", "POST"])
def run_task(task: str, authorization: str | None = Header(default=None)):
    _check(authorization)
    if task not in TASKS:
        raise HTTPException(404, "Tarefa desconhecida")
    with SessionLocal() as db:
        if task == "searches":
            from app.main import sync_source_catalog
            from app.models import SearchProfile
            from app.services.runner import run_search
            from app.services.scheduler import claim_due_profiles

            sync_source_catalog()
            done = []
            # Poucos por chamada para caber no tempo máximo da função; os demais ficam para a próxima.
            for sp_id in claim_due_profiles(db, limit=2):
                sp = db.get(SearchProfile, sp_id)
                try:
                    h = run_search(db, sp.user_id, sp.id, trigger="scheduled")
                    done.append({"profile": sp.id, "status": h.status, "new": h.total_new})
                except Exception as exc:  # uma falha não impede as demais
                    log.exception("Falha na pesquisa agendada %s", sp_id)
                    done.append({"profile": sp_id, "error": str(exc)[:200]})
            return {"ran": done}
        if task == "reminders":
            from app.services.notifier import send_reminders

            return {"sent": send_reminders(db)}
        if task == "links":
            from app.services.link_checker import check_links

            return check_links(db)
        from app.services.reports import send_weekly_reports

        return {"sent": send_weekly_reports(db)}
