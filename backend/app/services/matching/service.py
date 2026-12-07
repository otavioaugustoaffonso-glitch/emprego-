"""Aplica o matching (regras + IA opcional) e persiste em JobMatch."""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Job, JobMatch, ProfessionalProfile, Resume, UserPreferences
from app.services.credentials import get_credentials
from app.services.llm.client import LLMClient, LLMError
from app.services.matching.ai import ai_evaluate, combine
from app.services.matching.engine import compute_match

log = logging.getLogger(__name__)

PROFILE_FIELDS = [
    "full_name", "current_title", "desired_titles", "area", "seniority", "years_experience", "education", "education_level",
    "courses", "certifications", "experiences", "activities", "technical_skills", "soft_skills", "languages", "tools", "summary",
    "salary_min", "salary_ideal", "salary_currency", "work_modes", "city", "state", "country", "max_commute_km",
    "travel_available", "relocation_available", "contract_types", "keywords_required", "keywords_desired", "keywords_excluded",
]
JOB_FIELDS = [
    "id", "title", "company_name", "description", "requirements", "location", "city", "state", "country", "work_mode",
    "contract_type", "seniority", "salary_min", "salary_max", "salary_currency", "salary_period", "salary_text", "data_quality", "status",
]


def profile_dict(db: Session, user_id: int) -> dict[str, Any]:
    prof = db.scalar(select(ProfessionalProfile).where(ProfessionalProfile.user_id == user_id))
    d: dict[str, Any] = {k: getattr(prof, k) for k in PROFILE_FIELDS} if prof else {}
    prefs = db.scalar(select(UserPreferences).where(UserPreferences.user_id == user_id))
    d["blocked_companies"] = list(prefs.blocked_companies or []) if prefs else []
    resume = db.scalar(select(Resume).where(Resume.user_id == user_id).order_by(Resume.is_primary.desc(), Resume.created_at.desc()))
    d["resume_text"] = resume.text if resume else None
    return d


def job_dict(job: Job) -> dict[str, Any]:
    return {k: getattr(job, k) for k in JOB_FIELDS}


def user_weights(db: Session, user_id: int) -> dict[str, float]:
    prefs = db.scalar(select(UserPreferences).where(UserPreferences.user_id == user_id))
    return dict(prefs.match_weights or {}) if prefs else {}


def llm_for_user(db: Session, user_id: int) -> LLMClient | None:
    return LLMClient.from_credentials(get_credentials(db, user_id, "ai"))


def upsert_match(db: Session, user_id: int, job: Job, profile: dict, weights: dict, *, search_profile_id: int | None = None,
                 history_id: int | None = None, reason: str = "search") -> tuple[JobMatch, bool]:
    """Calcula a nota por regras e grava. Retorna (match, criado_agora)."""
    result = compute_match(profile, job_dict(job), weights)
    now = datetime.now(timezone.utc)
    match = db.scalar(select(JobMatch).where(JobMatch.user_id == user_id, JobMatch.job_id == job.id))
    created = match is None
    if created:
        match = JobMatch(user_id=user_id, job_id=job.id, search_profile_id=search_profile_id, history_id=history_id,
                         is_new=True, score_history=[], status="encontrada")
        db.add(match)
    keep_ai = match.ai_score is not None and not created
    previous = match.score
    match.rule_score = result.score
    analysis = result.analysis()
    if keep_ai and (match.analysis or {}).get("ai"):
        analysis["ai"] = match.analysis["ai"]
        match.score = 0 if result.excluded else int(round(0.6 * result.score + 0.4 * match.ai_score))
    else:
        match.score = result.score
        match.explanation = result.explanation
    match.breakdown = result.breakdown
    match.analysis = analysis
    match.excluded = result.excluded
    match.excluded_reason = result.excluded_reason
    if created or previous != match.score:
        hist = list(match.score_history or [])
        hist.append({"at": now.isoformat(), "score": match.score, "reason": reason})
        match.score_history = hist[-30:]
    db.flush()
    return match, created


def apply_ai(db: Session, client: LLMClient, match: JobMatch, job: Job, profile: dict, weights: dict) -> bool:
    rules = compute_match(profile, job_dict(job), weights)
    try:
        ai = ai_evaluate(client, profile, job_dict(job), rules)
    except LLMError as exc:
        log.warning("IA falhou para vaga %s: %s", job.id, exc)
        analysis = dict(match.analysis or {})
        analysis["ai_error"] = str(exc)
        match.analysis = analysis
        return False
    final, explanation, analysis = combine(rules, ai)
    match.ai_score = ai["score"]
    match.score = final
    match.explanation = explanation
    match.analysis = analysis
    hist = list(match.score_history or [])
    hist.append({"at": datetime.now(timezone.utc).isoformat(), "score": final, "reason": "ia"})
    match.score_history = hist[-30:]
    db.flush()
    return True


def rescore_user(db: Session, user_id: int) -> int:
    """Recalcula todas as notas (ex.: após editar o perfil ou os pesos)."""
    profile = profile_dict(db, user_id)
    weights = user_weights(db, user_id)
    count = 0
    for match in db.scalars(select(JobMatch).where(JobMatch.user_id == user_id)).all():
        job = db.get(Job, match.job_id)
        if job:
            upsert_match(db, user_id, job, profile, weights, reason="perfil atualizado")
            count += 1
    db.commit()
    return count
