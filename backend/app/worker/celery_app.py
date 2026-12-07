"""Celery + Redis: filas de pesquisa e agendador (Celery Beat).

O Beat dispara `dispatch_due_searches` a cada minuto; essa tarefa verifica quais
perfis de busca estão vencidos (intervalo de 30 min, 1 h, 6 h, diário ou horários
personalizados) e enfileira `run_search_task` para cada um.
"""
from celery import Celery
from celery.schedules import crontab

from app.core.config import settings

celery_app = Celery("jobfinder", broker=settings.redis_url, backend=settings.redis_url, include=["app.worker.tasks"])
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="America/Sao_Paulo",
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_time_limit=60 * 20,
    task_soft_time_limit=60 * 15,
    result_expires=3600 * 24,
    beat_schedule={
        "dispatch-due-searches": {"task": "app.worker.tasks.dispatch_due_searches", "schedule": float(settings.scheduler_tick_seconds)},
        "check-links": {"task": "app.worker.tasks.check_links_task", "schedule": 3600.0 * 3},
        "send-reminders": {"task": "app.worker.tasks.send_reminders_task", "schedule": 900.0},
        "weekly-report": {"task": "app.worker.tasks.weekly_report_task", "schedule": crontab(hour=8, minute=7, day_of_week=1)},
    },
)
