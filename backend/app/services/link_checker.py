"""Verificação de vagas expiradas.

- Greenhouse / Lever / Ashby: consulta a API pública da própria vaga (404 = encerrada).
- Demais domínios com acesso permitido: requisição HEAD/GET ao link original (404/410 = encerrada).
- LinkedIn e Indeed NÃO são verificados automaticamente (respeito aos termos de uso);
  a vaga fica com status "ativa" até que o usuário a marque ou até expirar por idade.
- Vagas com mais de 60 dias sem serem vistas novamente passam para "unknown" (possivelmente expiradas).
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Job
from app.services.sources.base import rate_limiter

log = logging.getLogger(__name__)
SKIP_DOMAINS = re.compile(r"(linkedin\.com|indeed\.|glassdoor\.|catho\.com\.br|infojobs\.com\.br|google\.)", re.I)
CLOSED_TEXT = re.compile(r"(no longer accepting applications|this job (is no longer available|has expired)|vaga (encerrada|expirada|finalizada)|"
                         r"n[aã]o est[aá] mais dispon[ií]vel|position has been filled)", re.I)


def _api_url(job: Job) -> str | None:
    board = (job.raw or {}).get("board")
    if job.source_key == "greenhouse" and board:
        return f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs/{job.external_id.split(':', 1)[-1]}"
    if job.source_key == "lever" and board:
        return f"https://api.lever.co/v0/postings/{board}/{job.external_id.split(':', 1)[-1]}"
    return None


def check_job(job: Job, client: httpx.Client) -> str:
    """Retorna active | expired | unknown."""
    url = _api_url(job) or job.url
    if not _api_url(job) and SKIP_DOMAINS.search(url):
        return job.status or "active"
    host = httpx.URL(url).host
    rate_limiter.wait("linkcheck:" + host, 20)
    try:
        resp = client.get(url)
    except httpx.HTTPError:
        return "unknown"
    if resp.status_code in (404, 410):
        return "expired"
    if resp.status_code >= 400:
        return job.status or "active"
    if job.source_key == "ashby":
        return "active"
    if "html" in resp.headers.get("content-type", "") and CLOSED_TEXT.search(resp.text[:200000]):
        return "expired"
    return "active"


def check_links(db: Session, limit: int = 60) -> dict[str, int]:
    now = datetime.now(timezone.utc)
    stats = {"checked": 0, "expired": 0, "stale": 0}
    # vagas antigas sem reaparecer nas buscas
    for job in db.scalars(select(Job).where(Job.status == "active", Job.last_seen_at < now - timedelta(days=60))).all():
        job.status = "unknown"
        stats["stale"] += 1
    if not settings.link_check_enabled:
        db.commit()
        return stats
    jobs = db.scalars(
        select(Job).where(Job.status == "active", or_(Job.last_checked_at.is_(None), Job.last_checked_at < now - timedelta(hours=24)))
        .order_by(Job.last_checked_at.asc().nullsfirst()).limit(limit)
    ).all()
    with httpx.Client(timeout=15, follow_redirects=True, headers={"User-Agent": settings.http_user_agent}) as client:
        for job in jobs:
            status = check_job(job, client)
            job.last_checked_at = now
            stats["checked"] += 1
            if status == "expired":
                job.status = "expired"
                stats["expired"] += 1
    db.commit()
    return stats
