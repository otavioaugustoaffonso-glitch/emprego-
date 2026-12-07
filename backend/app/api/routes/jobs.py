from datetime import datetime, timedelta, timezone
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import and_, case, func, or_, select, update
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.db.session import get_db
from app.models import Application, Job, JobMatch, User
from app.schemas import MatchUpdate
from app.services.link_checker import check_job
from app.services.matching.engine import compute_match
from app.services.matching.service import apply_ai, job_dict, llm_for_user, profile_dict, user_weights
from app.services.reports import export_rows, to_csv, to_xlsx

router = APIRouter(prefix="/api/jobs", tags=["vagas"])
MODE = {"remote": "Remoto", "hybrid": "Híbrido", "onsite": "Presencial"}


def job_out(job: Job, match: JobMatch | None, full: bool = False) -> dict:
    d = {
        "id": job.id, "title": job.title, "company": job.company_name, "location": job.location, "city": job.city, "state": job.state,
        "country": job.country, "work_mode": job.work_mode, "contract_type": job.contract_type, "seniority": job.seniority,
        "salary_min": job.salary_min, "salary_max": job.salary_max, "salary_currency": job.salary_currency, "salary_period": job.salary_period,
        "salary_text": job.salary_text, "posted_at": job.posted_at, "discovered_at": job.discovered_at, "last_checked_at": job.last_checked_at,
        "source_key": job.source_key, "source": job.source_name, "via": job.via, "url": job.url, "apply_url": job.apply_url,
        "status": job.status, "is_republished": job.is_republished, "duplicate_of_id": job.duplicate_of_id, "data_quality": job.data_quality,
        "tags": job.tags, "summary": (job.description or "")[:320] or None,
        "posted_at_precision": (job.raw or {}).get("posted_at_precision"), "also_found_in": (job.raw or {}).get("also_found_in", []),
    }
    if match:
        d.update({"score": match.score, "rule_score": match.rule_score, "ai_score": match.ai_score, "is_new": match.is_new,
                  "match_status": match.status, "excluded": match.excluded, "excluded_reason": match.excluded_reason,
                  "confidence": (match.analysis or {}).get("confidence")})
    if full:
        d.update({"description": job.description, "requirements": job.requirements, "raw_meta": {k: v for k, v in (job.raw or {}).items() if k not in ("snippet",)}})
        if match:
            d.update({"breakdown": match.breakdown, "analysis": match.analysis, "explanation": match.explanation, "score_history": match.score_history})
    return d


@router.get("")
def list_jobs(
    q: str | None = Query(None, max_length=200),
    min_score: int = Query(0, ge=0, le=100),
    work_mode: str | None = None,
    source: str | None = None,
    company: str | None = Query(None, max_length=200),
    location: str | None = Query(None, max_length=200),
    match_status: str | None = None,
    job_status: Literal["active", "expired", "unknown", "all"] = "active",
    only_new: bool = False,
    posted_within_days: int | None = Query(None, ge=1, le=365),
    salary_min: float | None = Query(None, ge=0),
    with_salary: bool = False,
    include_excluded: bool = False,
    sort: Literal["score", "recent", "discovered", "salary", "company", "location"] = "score",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(JobMatch, Job).join(Job, Job.id == JobMatch.job_id).where(JobMatch.user_id == user.id)
    if not include_excluded:
        stmt = stmt.where(JobMatch.excluded.is_(False))
    if min_score:
        stmt = stmt.where(JobMatch.score >= min_score)
    if work_mode:
        stmt = stmt.where(Job.work_mode.is_(None) if work_mode == "unknown" else Job.work_mode == work_mode)
    if source:
        stmt = stmt.where(Job.source_key.in_(source.split(",")))
    if company:
        stmt = stmt.where(Job.company_name.ilike(f"%{company}%"))
    if location:
        stmt = stmt.where(Job.location.ilike(f"%{location}%"))
    if match_status:
        stmt = stmt.where(JobMatch.status.in_(match_status.split(",")))
    if job_status != "all":
        stmt = stmt.where(Job.status == job_status)
    if only_new:
        stmt = stmt.where(JobMatch.is_new.is_(True))
    if posted_within_days:
        since = datetime.now(timezone.utc) - timedelta(days=posted_within_days)
        stmt = stmt.where(or_(Job.posted_at >= since, and_(Job.posted_at.is_(None), Job.discovered_at >= since)))
    if with_salary:
        stmt = stmt.where(or_(Job.salary_min.is_not(None), Job.salary_max.is_not(None)))
    if salary_min:
        top = func.coalesce(Job.salary_max, Job.salary_min)
        monthly = case((Job.salary_period == "year", top / 12), (Job.salary_period == "hour", top * 168), else_=top)
        stmt = stmt.where(monthly >= salary_min)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Job.title.ilike(like), Job.company_name.ilike(like), Job.description.ilike(like)))
    order = {
        "score": [JobMatch.score.desc(), Job.posted_at.desc().nullslast()],
        "recent": [Job.posted_at.desc().nullslast(), Job.discovered_at.desc()],
        "discovered": [Job.discovered_at.desc()],
        "salary": [func.coalesce(Job.salary_max, Job.salary_min).desc().nullslast(), JobMatch.score.desc()],
        "company": [Job.company_name.asc().nullslast(), JobMatch.score.desc()],
        "location": [Job.location.asc().nullslast(), JobMatch.score.desc()],
    }[sort]
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.execute(stmt.order_by(*order).offset((page - 1) * page_size).limit(page_size)).all()
    items = [job_out(j, m) for m, j in rows]
    return {"total": total, "page": page, "page_size": page_size, "items": items}


@router.get("/sources")
def job_sources(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.execute(select(Job.source_key, Job.source_name, func.count()).join(JobMatch, JobMatch.job_id == Job.id)
                      .where(JobMatch.user_id == user.id).group_by(Job.source_key, Job.source_name)).all()
    return [{"key": k, "name": n, "count": c} for k, n, c in rows]


@router.get("/export")
def export(format: Literal["csv", "xlsx"] = "csv", ids: str | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    job_ids = [int(x) for x in ids.split(",") if x.strip().isdigit()] if ids else None
    rows = export_rows(db, user.id, job_ids)
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    if format == "xlsx":
        return Response(to_xlsx(rows), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": f'attachment; filename="vagas-{stamp}.xlsx"'})
    return Response(to_csv(rows), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="vagas-{stamp}.csv"'})


@router.get("/compare")
def compare(ids: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    job_ids = [int(x) for x in ids.split(",") if x.strip().isdigit()][:5]
    out = []
    for jid in job_ids:
        job = db.get(Job, jid)
        match = db.scalar(select(JobMatch).where(JobMatch.user_id == user.id, JobMatch.job_id == jid))
        if job and match:
            out.append(job_out(job, match, full=True))
    return out


@router.post("/mark-all-seen")
def mark_all_seen(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.execute(update(JobMatch).where(JobMatch.user_id == user.id, JobMatch.is_new.is_(True)).values(is_new=False, seen_at=datetime.now(timezone.utc)))
    db.commit()
    return {"ok": True}


def _get(db: Session, user: User, job_id: int) -> tuple[Job, JobMatch]:
    job = db.get(Job, job_id)
    match = db.scalar(select(JobMatch).where(JobMatch.user_id == user.id, JobMatch.job_id == job_id))
    if not job or not match:
        raise HTTPException(404, "Vaga não encontrada")
    return job, match


@router.get("/{job_id}")
def detail(job_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    job, match = _get(db, user, job_id)
    if match.is_new:
        match.is_new = False
        match.seen_at = datetime.now(timezone.utc)
        db.commit()
    data = job_out(job, match, full=True)
    app_ = db.scalar(select(Application).where(Application.user_id == user.id, Application.job_id == job_id))
    data["application_id"] = app_.id if app_ else None
    if job.duplicate_of_id:
        prev = db.get(Job, job.duplicate_of_id)
        data["previous_posting"] = {"id": prev.id, "discovered_at": prev.discovered_at, "url": prev.url, "status": prev.status} if prev else None
    return data


@router.patch("/{job_id}")
def update_match(job_id: int, data: MatchUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    job, match = _get(db, user, job_id)
    if data.seen is not None:
        match.is_new = not data.seen
        match.seen_at = datetime.now(timezone.utc) if data.seen else None
    if data.status:
        from app.api.routes.applications import set_status

        set_status(db, user.id, job.id, data.status, confirm=False)
    db.commit()
    return job_out(job, match)


@router.post("/{job_id}/ai-analyze")
def ai_analyze(job_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    job, match = _get(db, user, job_id)
    client = llm_for_user(db, user.id)
    if not client:
        raise HTTPException(400, "Configure um provedor de IA em Configurações > Integrações.")
    ok = apply_ai(db, client, match, job, profile_dict(db, user.id), user_weights(db, user.id))
    db.commit()
    if not ok:
        raise HTTPException(502, (match.analysis or {}).get("ai_error", "Falha na análise de IA"))
    return job_out(job, match, full=True)


@router.post("/{job_id}/check-link")
def check_link(job_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    job, match = _get(db, user, job_id)
    with httpx.Client(timeout=15, follow_redirects=True, headers={"User-Agent": settings.http_user_agent}) as client:
        status = check_job(job, client)
    job.last_checked_at = datetime.now(timezone.utc)
    if status in ("active", "expired"):
        job.status = status
    db.commit()
    return {"status": job.status, "checked_at": job.last_checked_at, "note": "LinkedIn/Indeed/Glassdoor não são verificados automaticamente (termos de uso)."}


@router.post("/{job_id}/resume-analysis")
def resume_analysis(job_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Análise do currículo em relação à vaga + sugestões de palavras-chave."""
    job, match = _get(db, user, job_id)
    profile = profile_dict(db, user.id)
    if not profile.get("resume_text"):
        raise HTTPException(400, "Importe um currículo no Perfil para usar esta análise.")
    result = compute_match(profile, job_dict(job), user_weights(db, user.id))
    from app.services.normalize import norm
    from app.services.skills import find_skills

    resume_skills = find_skills(profile["resume_text"], "tech", profile.get("technical_skills"))
    job_skills = list(dict.fromkeys((result.extracted.get("skills_required") or []) + (result.extracted.get("skills_desirable") or [])))
    in_resume = [s for s in job_skills if s in resume_skills or norm(s) in norm(profile["resume_text"])]
    coverage = round(100 * len(in_resume) / len(job_skills)) if job_skills else None
    out = {"job_keywords": job_skills, "found_in_resume": in_resume, "missing_in_resume": [s for s in job_skills if s not in in_resume],
           "keyword_coverage": coverage, "suggestions": result.resume_keywords, "ai": None}
    client = llm_for_user(db, user.id)
    if client:
        from app.services.llm.client import LLMError

        try:
            out["ai"] = client.complete_json(
                "Você é um especialista em currículos e ATS. Use apenas os textos fornecidos; não invente experiências. Responda só JSON em pt-BR.",
                f"VAGA: {job.title}\n{(job.description or '')[:6000]}\n\nCURRÍCULO:\n{profile['resume_text'][:8000]}\n\n"
                'Formato: {"aderencia": 0-100, "pontos_fortes": [str], "lacunas": [str], "palavras_chave_sugeridas": [str], '
                '"ajustes_recomendados": [str]}', max_tokens=1500)
        except LLMError as exc:
            out["ai_error"] = str(exc)
    return out
