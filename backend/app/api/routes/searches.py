from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, search_limiter
from app.db.session import get_db
from app.models import ProfessionalProfile, SearchHistory, SearchProfile, SearchQuery, User
from app.schemas import ManualSearchIn, SearchProfileIn, SearchProfileOut
from app.services.dispatch import enqueue_search
from app.services.queries import build_plan, keyword_combinations
from app.services.runner import run_search
from app.services.scheduler import compute_next_run

router = APIRouter(prefix="/api", tags=["pesquisas"])


def _own(db: Session, sp_id: int, user: User) -> SearchProfile:
    sp = db.get(SearchProfile, sp_id)
    if not sp or sp.user_id != user.id:
        raise HTTPException(404, "Perfil de busca não encontrado")
    return sp


def _history_out(h: SearchHistory) -> dict:
    return {"id": h.id, "search_profile_id": h.search_profile_id, "trigger": h.trigger, "status": h.status, "started_at": h.started_at,
            "finished_at": h.finished_at, "params": h.params, "total_fetched": h.total_fetched, "total_new": h.total_new,
            "total_duplicates": h.total_duplicates, "total_matched": h.total_matched, "errors": h.errors}


@router.get("/search-profiles", response_model=list[SearchProfileOut])
def list_profiles(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.scalars(select(SearchProfile).where(SearchProfile.user_id == user.id).order_by(SearchProfile.id)).all()


@router.post("/search-profiles", response_model=SearchProfileOut)
def create_profile(data: SearchProfileIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sp = SearchProfile(user_id=user.id, **data.model_dump())
    sp.next_run_at = compute_next_run(sp, datetime.now(timezone.utc), user.timezone)
    db.add(sp)
    db.commit()
    return sp


@router.put("/search-profiles/{sp_id}", response_model=SearchProfileOut)
def update_profile(sp_id: int, data: SearchProfileIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sp = _own(db, sp_id, user)
    for k, v in data.model_dump().items():
        setattr(sp, k, v)
    sp.next_run_at = compute_next_run(sp, datetime.now(timezone.utc), user.timezone)
    db.commit()
    return sp


@router.delete("/search-profiles/{sp_id}")
def delete_profile(sp_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(_own(db, sp_id, user))
    db.commit()
    return {"ok": True}


@router.get("/search-profiles/{sp_id}/preview")
def preview_queries(sp_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Mostra as palavras-chave e consultas que serão geradas."""
    sp = _own(db, sp_id, user)
    prof = db.scalar(select(ProfessionalProfile).where(ProfessionalProfile.user_id == user.id))
    plan = build_plan(prof, sp)
    return {"titles": plan.titles, "keywords": plan.keywords, "locations": plan.locations, "remote_only": plan.remote_only,
            "combinations": keyword_combinations(plan), "example_google": [f"site:linkedin.com/jobs/view {c}" for c in keyword_combinations(plan)[:3]]}


@router.post("/search-profiles/{sp_id}/run")
def run_profile(sp_id: int, wait: bool = False, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    search_limiter.hit(f"search:{user.id}")
    sp = _own(db, sp_id, user)
    if wait:
        return _history_out(run_search(db, user.id, sp.id, trigger="manual"))
    mode = enqueue_search(user.id, sp.id, "manual")
    return {"queued": True, "mode": mode}


@router.post("/searches/run")
def manual_search(data: ManualSearchIn, wait: bool = False, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Busca manual: palavras-chave, empresa, cargo+região, internacional, só remotas."""
    search_limiter.hit(f"search:{user.id}")
    overrides = data.model_dump()
    if not (data.titles or data.keywords or data.companies):
        # Sem termos na busca manual, usa os cargos do perfil (desejados ou atual).
        prof = db.scalar(select(ProfessionalProfile).where(ProfessionalProfile.user_id == user.id))
        if not prof or not (prof.desired_titles or prof.current_title):
            raise HTTPException(422, "Informe ao menos um cargo, palavra-chave ou empresa (ou preencha os cargos desejados no perfil).")
    if data.companies and not (data.titles or data.keywords):
        overrides["keywords"] = []
        overrides["titles"] = []
    if wait:
        return _history_out(run_search(db, user.id, None, trigger="manual", overrides=overrides))
    mode = enqueue_search(user.id, None, "manual", overrides)
    return {"queued": True, "mode": mode}


@router.get("/searches")
def list_history(limit: int = Query(30, le=200), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(SearchHistory).where(SearchHistory.user_id == user.id).order_by(SearchHistory.started_at.desc()).limit(limit)).all()
    return [_history_out(h) for h in rows]


@router.get("/searches/{history_id}")
def history_detail(history_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    h = db.get(SearchHistory, history_id)
    if not h or h.user_id != user.id:
        raise HTTPException(404, "Pesquisa não encontrada")
    queries = db.scalars(select(SearchQuery).where(SearchQuery.history_id == h.id).order_by(SearchQuery.id)).all()
    return {**_history_out(h), "queries": [{"source": q.source_key, "query": q.query, "location": q.location, "results": q.results,
                                             "status": q.status, "error": q.error, "duration_ms": q.duration_ms} for q in queries]}
