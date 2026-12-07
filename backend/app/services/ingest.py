"""Persistência de vagas com deduplicação e detecção de republicação.

Ordem de verificação:
1. Mesma fonte + mesmo id externo  -> mesma vaga (atualiza "visto por último").
2. Mesma URL canônica              -> mesma vaga vinda de outra fonte (enriquece dados).
3. Mesmo fingerprint (título+empresa+cidade), empresa conhecida:
   - se a vaga anterior expirou ou foi descoberta há > 30 dias -> REPUBLICADA (nova linha, ligada à anterior);
   - senão -> duplicata entre fontes (enriquece a existente).
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Company, Job
from app.services.job_parser import extract_job_requirements
from app.services.normalize import (
    canonical_url,
    detect_seniority,
    detect_work_mode,
    salary_from_description,
    job_fingerprint,
    normalize_company,
    parse_location,
)
from app.services.sources.base import RawJob, raw_to_dict

log = logging.getLogger(__name__)
REPUBLISH_AFTER = timedelta(days=30)


def _valid_url(url: str | None) -> bool:
    if not url:
        return False
    parts = urlsplit(url)
    return parts.scheme in ("http", "https") and bool(parts.netloc)


def get_or_create_company(db: Session, name: str | None, ats: tuple[str, str] | None = None) -> Company | None:
    n = normalize_company(name)
    if not n:
        return None
    company = db.scalar(select(Company).where(Company.normalized_name == n))
    if company is None:
        company = Company(name=name.strip()[:255], normalized_name=n[:255], ats={})
        db.add(company)
        db.flush()
    if ats:
        current = dict(company.ats or {})
        if current.get(ats[0]) != ats[1]:
            current[ats[0]] = ats[1]
            company.ats = current
    return company


def _apply(job: Job, raw: RawJob, overwrite: bool) -> None:
    """Copia campos do RawJob. Com overwrite=False só preenche lacunas (nunca apaga dado real)."""
    loc = parse_location(raw.location)
    if raw.salary_min is None and raw.salary_max is None and not raw.salary_text:
        sal = salary_from_description(raw.description)
        if sal:
            raw.salary_min, raw.salary_max, raw.salary_currency, raw.salary_period = sal.min, sal.max, sal.currency, sal.period
            raw.salary_text = f"{sal.text} (informado na descrição)"
    fields = {
        "title": raw.title[:500], "company_name": (raw.company or None) and raw.company[:255], "description": raw.description,
        "location": raw.location and raw.location[:255], "city": loc.city and loc.city[:120], "state": loc.state, "country": loc.country,
        "work_mode": raw.work_mode or detect_work_mode(raw.title, raw.location, (raw.description or "")[:3000]),
        "contract_type": raw.contract_type and raw.contract_type[:32], "seniority": detect_seniority(raw.title, raw.description),
        "salary_min": raw.salary_min, "salary_max": raw.salary_max, "salary_currency": raw.salary_currency,
        "salary_period": raw.salary_period, "salary_text": raw.salary_text and raw.salary_text[:255],
        "posted_at": raw.posted_at, "apply_url": raw.apply_url and raw.apply_url[:1000], "via": raw.via and raw.via[:160],
    }
    for key, value in fields.items():
        if value in (None, "", []):
            continue
        if overwrite or getattr(job, key) in (None, "", []):
            setattr(job, key, value)
    if raw.tags and (overwrite or not job.tags):
        job.tags = [t for t in raw.tags if t][:20]
    if raw.data_quality == "full" and job.data_quality != "full":
        job.data_quality = "full"
        if raw.description:
            job.description = raw.description


def upsert_job(db: Session, raw: RawJob) -> tuple[Job | None, str]:
    """Retorna (vaga, situação) com situação em: new | republished | seen | duplicate | invalid."""
    if not raw.title or not _valid_url(raw.url):
        return None, "invalid"
    now = datetime.now(timezone.utc)
    canon = canonical_url(raw.url)[:1000]
    loc = parse_location(raw.location)
    fp = job_fingerprint(raw.title, raw.company, loc.city or raw.location)
    ext_id = str(raw.external_id)[:255]

    job = db.scalar(select(Job).where(Job.source_key == raw.source_key, Job.external_id == ext_id))
    if job:
        job.last_seen_at = now
        _apply(job, raw, overwrite=True)
        if raw.status == "expired":
            job.status = "expired"
        return job, "seen"

    job = db.scalar(select(Job).where(Job.canonical_url == canon).order_by(Job.id))
    if job:
        job.last_seen_at = now
        _apply(job, raw, overwrite=False)
        _merge_sources(job, raw)
        return job, "duplicate"

    company_n = normalize_company(raw.company)
    previous = None
    if company_n:
        previous = db.scalar(select(Job).where(Job.fingerprint == fp, Job.duplicate_of_id.is_(None)).order_by(Job.discovered_at.desc()))
    if previous is not None:
        old = previous.discovered_at if previous.discovered_at.tzinfo else previous.discovered_at.replace(tzinfo=timezone.utc)
        if previous.status == "expired" or now - old > REPUBLISH_AFTER:
            new = _create(db, raw, canon, fp, now)
            new.is_republished = True
            new.duplicate_of_id = previous.id
            return new, "republished"
        previous.last_seen_at = now
        _apply(previous, raw, overwrite=False)
        _merge_sources(previous, raw)
        return previous, "duplicate"

    return _create(db, raw, canon, fp, now), "new"


def _merge_sources(job: Job, raw: RawJob) -> None:
    raw_data = dict(job.raw or {})
    also = list(raw_data.get("also_found_in", []))
    entry = {"source": raw.source_name, "url": raw.url}
    if entry not in also and raw.url != job.url:
        also.append(entry)
        raw_data["also_found_in"] = also[:10]
        job.raw = raw_data


def _create(db: Session, raw: RawJob, canon: str, fp: str, now: datetime) -> Job:
    ats = raw.raw.get("ats") if isinstance(raw.raw, dict) else None
    company = get_or_create_company(db, raw.company, tuple(ats) if ats else None)
    job = Job(
        source_key=raw.source_key, source_name=raw.source_name[:120], external_id=str(raw.external_id)[:255], title=raw.title[:500],
        url=raw.url[:1000], canonical_url=canon, fingerprint=fp, discovered_at=now, last_seen_at=now,
        status=raw.status, data_quality=raw.data_quality, company_id=company.id if company else None,
        raw={k: v for k, v in raw_to_dict(raw)["raw"].items() if v is not None},
    )
    _apply(job, raw, overwrite=True)
    job.requirements = extract_job_requirements(job.title, job.description)
    db.add(job)
    db.flush()
    return job


def discovered_ats_tokens(db: Session) -> dict[str, list[str]]:
    """Tokens de ATS descobertos em resultados de busca (para pesquisar o quadro completo da empresa)."""
    out: dict[str, list[str]] = {}
    for company in db.scalars(select(Company).where(Company.ats.is_not(None))).all():
        for ats, token in (company.ats or {}).items():
            out.setdefault(ats, []).append(token)
    return out
