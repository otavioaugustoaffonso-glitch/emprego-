from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models import ProfessionalProfile, SearchQuery, User, UserSourceSetting
from app.schemas import SourceSettingIn
from app.services.credentials import source_credentials
from app.services.queries import build_plan
from app.services.runner import is_enabled
from app.services.sources.base import SourceContext, SourceError
from app.services.sources.registry import PROVIDER_ONLY, REGISTRY, all_connectors
from app.services.sources.web_search import SiteSearchConnector, pick_provider

router = APIRouter(prefix="/api/sources", tags=["fontes"])


@router.get("")
def list_sources(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    settings_map = {s.source_key: s for s in db.scalars(select(UserSourceSetting).where(UserSourceSetting.user_id == user.id)).all()}
    since = datetime.now(timezone.utc) - timedelta(days=1)
    counts = dict(db.execute(select(SearchQuery.source_key, func.count()).where(SearchQuery.user_id == user.id, SearchQuery.created_at >= since)
                             .group_by(SearchQuery.source_key)).all())
    errors = dict(db.execute(select(SearchQuery.source_key, func.count()).where(SearchQuery.user_id == user.id, SearchQuery.created_at >= since,
                                                                                 SearchQuery.status == "error").group_by(SearchQuery.source_key)).all())
    out = []
    for conn in all_connectors():
        st = settings_map.get(conn.key)
        ctx = SourceContext(user_id=user.id, credentials=source_credentials(db, user.id, conn), config=dict(st.config or {}) if st else {})
        configured, msg = conn.check_configured(ctx)
        meta = conn.metadata()
        quota_key = conn.key
        if isinstance(conn, SiteSearchConnector):
            try:
                quota_key = pick_provider(ctx)[0].key
            except SourceError:
                quota_key = "serpapi"
        out.append({
            **meta, "enabled": is_enabled(conn, st), "configured": configured, "config_message": None if configured else msg,
            "status": (st.status if st else "unknown") if configured else "not_configured", "last_run_at": st.last_run_at if st else None,
            "last_error": st.last_error if st else None, "config": st.config if st else {}, "user_daily_quota": st.daily_quota if st else None,
            "queries_24h": counts.get(quota_key, 0) if conn.key not in PROVIDER_ONLY else counts.get(conn.key, 0),
            "errors_24h": errors.get(conn.key, 0), "provider_only": conn.key in PROVIDER_ONLY,
            "default_companies": list(getattr(conn, "default_tokens", ()) or []),
        })
    return out


@router.put("/{key}")
def update_source(key: str, data: SourceSettingIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if key not in REGISTRY:
        raise HTTPException(404, "Fonte desconhecida")
    st = db.scalar(select(UserSourceSetting).where(UserSourceSetting.user_id == user.id, UserSourceSetting.source_key == key))
    if st is None:
        st = UserSourceSetting(user_id=user.id, source_key=key, enabled=REGISTRY[key].default_enabled, config={})
        db.add(st)
    if data.enabled is not None:
        st.enabled = data.enabled
    if data.config is not None:
        cfg = {}
        for k, v in data.config.items():
            if isinstance(v, list):
                cfg[k] = [str(x).strip()[:100] for x in v if str(x).strip()][:50]
            elif isinstance(v, (str, int, float, bool)) or v is None:
                cfg[k] = v if not isinstance(v, str) else v[:200]
        st.config = cfg
    if data.daily_quota is not None:
        st.daily_quota = data.daily_quota or None
    db.commit()
    return {"ok": True}


@router.post("/{key}/test")
def test_source(key: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Executa uma consulta real de teste na fonte, usando o primeiro cargo do perfil."""
    conn = REGISTRY.get(key)
    if not conn:
        raise HTTPException(404, "Fonte desconhecida")
    st = db.scalar(select(UserSourceSetting).where(UserSourceSetting.user_id == user.id, UserSourceSetting.source_key == key))
    ctx = SourceContext(user_id=user.id, credentials=source_credentials(db, user.id, conn), config=dict(st.config or {}) if st else {})
    ok, msg = conn.check_configured(ctx)
    if not ok:
        return {"ok": False, "message": msg}
    if key in PROVIDER_ONLY:
        try:
            hits = conn.web_search('vagas "analista" site:linkedin.com/jobs/view', ctx)
            return {"ok": True, "message": f"Conexão OK: {len(hits)} resultados.", "sample": [{"title": h.title, "url": h.url} for h in hits[:5]]}
        except SourceError as exc:
            return {"ok": False, "message": str(exc)}
    prof = db.scalar(select(ProfessionalProfile).where(ProfessionalProfile.user_id == user.id))
    plan = build_plan(prof, None, {"max_queries": 1})
    if not plan.titles and not plan.keywords:
        plan.titles = ["analista"]
    specs = conn.build_queries(plan, ctx)[:1]
    if not specs:
        return {"ok": False, "message": "Nenhuma consulta gerada (configure as empresas desta fonte)."}
    try:
        jobs = conn.search(specs[0], ctx)
    except SourceError as exc:
        return {"ok": False, "message": str(exc)}
    return {"ok": True, "message": f"Consulta '{specs[0].label()}' retornou {len(jobs)} vagas.",
            "sample": [{"title": j.title, "company": j.company, "url": j.url} for j in jobs[:5]]}


@router.get("/{key}/history")
def source_history(key: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(SearchQuery).where(SearchQuery.user_id == user.id, SearchQuery.source_key == key)
                      .order_by(SearchQuery.created_at.desc()).limit(50)).all()
    return [{"query": r.query, "results": r.results, "status": r.status, "error": r.error, "created_at": r.created_at, "duration_ms": r.duration_ms}
            for r in rows]
