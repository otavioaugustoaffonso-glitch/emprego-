"""Execução de uma pesquisa completa.

1. Lê o perfil   2. Gera palavras-chave/consultas   3. Consulta as fontes ativas (em paralelo)
4. Coleta        5. Extrai/normaliza                6. Elimina duplicidades
7. Calcula compatibilidade (regras + IA)            8. Salva   9. Identifica novas   10. Notifica
Falhas de uma fonte são registradas e não interrompem as demais.
"""
from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import (
    JobMatch,
    ProfessionalProfile,
    SearchHistory,
    SearchProfile,
    SearchQuery,
    User,
    UserSourceSetting,
)
from app.services.credentials import source_credentials
from app.services.ingest import discovered_ats_tokens, upsert_job
from app.services.matching.service import apply_ai, llm_for_user, profile_dict, upsert_match, user_weights
from app.services.notifier import notify_matches
from app.services.queries import build_plan
from app.services.scheduler import compute_next_run
from app.services.sources.base import (
    JobSourceConnector,
    QueryPlan,
    QuerySpec,
    QuotaExceeded,
    RawJob,
    SourceContext,
    SourceError,
    SourceNotConfigured,
)
from app.services.sources.registry import PROVIDER_ONLY, all_connectors
from app.services.sources.web_search import SiteSearchConnector, group_site_specs, pick_provider

log = logging.getLogger(__name__)
REMOTE_BOARDS = {"remotive", "remoteok", "weworkremotely"}
MAX_SPECS_PER_SOURCE = 25


@dataclass
class SourceOutcome:
    key: str
    jobs: list[RawJob] = field(default_factory=list)
    queries: list[dict[str, Any]] = field(default_factory=list)
    status: str = "ok"
    error: str | None = None


def user_source_settings(db: Session, user_id: int) -> dict[str, UserSourceSetting]:
    rows = db.scalars(select(UserSourceSetting).where(UserSourceSetting.user_id == user_id)).all()
    return {r.source_key: r for r in rows}


def is_enabled(conn: JobSourceConnector, setting: UserSourceSetting | None) -> bool:
    return setting.enabled if setting is not None else conn.default_enabled


def select_connectors(db: Session, user_id: int, plan: QueryPlan, profile: dict, only: list[str] | None) -> list[JobSourceConnector]:
    settings_map = user_source_settings(db, user_id)
    wants_remote = plan.remote_only or plan.international or "remote" in (profile.get("work_modes") or [])
    selected = []
    for conn in all_connectors():
        if conn.key in PROVIDER_ONLY:
            continue
        if only and conn.key not in only:
            continue
        if not only and not is_enabled(conn, settings_map.get(conn.key)):
            continue
        if not only and conn.key in REMOTE_BOARDS and not wants_remote:
            continue
        if not only and conn.region in ("intl", "europe") and not plan.international:
            continue
        selected.append(conn)
    return selected


def queries_today(db: Session, user_id: int, source_key: str) -> int:
    since = datetime.now(timezone.utc) - timedelta(days=1)
    return db.scalar(select(func.count(SearchQuery.id)).where(SearchQuery.user_id == user_id, SearchQuery.source_key == source_key,
                                                              SearchQuery.created_at >= since, SearchQuery.status != "cached")) or 0


def _run_specs(conn: JobSourceConnector, specs: list[QuerySpec], ctx: SourceContext, quota_left: int | None, quota_key: str) -> SourceOutcome:
    out = SourceOutcome(key=quota_key)
    for spec in specs[:MAX_SPECS_PER_SOURCE]:
        if quota_left is not None and quota_left <= 0:
            out.status, out.error = "quota", "Cota diária atingida; consultas restantes adiadas."
            break
        t0 = time.monotonic()
        try:
            jobs = conn.search(spec, ctx)
            out.jobs.extend(jobs)
            out.queries.append({"query": spec.label(), "location": spec.location, "results": len(jobs), "status": "ok",
                                "ms": int((time.monotonic() - t0) * 1000)})
            if quota_left is not None:
                quota_left -= 1
        except SourceNotConfigured as exc:
            out.status, out.error = "not_configured", str(exc)
            break
        except QuotaExceeded as exc:
            out.status, out.error = "quota", str(exc)
            out.queries.append({"query": spec.label(), "results": 0, "status": "error", "error": str(exc), "ms": 0})
            break
        except SourceError as exc:
            out.status, out.error = "error", str(exc)
            out.queries.append({"query": spec.label(), "location": spec.location, "results": 0, "status": "error", "error": str(exc),
                                "ms": int((time.monotonic() - t0) * 1000)})
        except Exception as exc:  # erro inesperado num conector não derruba a pesquisa
            log.exception("Erro inesperado em %s", conn.key)
            out.status, out.error = "error", f"Erro inesperado: {exc.__class__.__name__}: {exc}"[:500]
            out.queries.append({"query": spec.label(), "results": 0, "status": "error", "error": out.error, "ms": 0})
    if out.status == "error" and out.jobs:
        out.status = "partial"
    return out


def _enrich_from_ats(raw: RawJob) -> None:
    """Resultados do Google que apontam para Greenhouse/Lever: busca a vaga completa pela API pública."""
    ats = raw.raw.get("ats")
    if not ats:
        return
    import re

    from app.services.normalize import html_to_text, parse_date
    from app.services.sources.ats import GreenhouseConnector, LeverConnector

    try:
        if ats[0] == "greenhouse":
            m = re.search(r"/jobs/(\d+)", raw.url)
            if m:
                data = GreenhouseConnector().get_json(f"https://boards-api.greenhouse.io/v1/boards/{ats[1]}/jobs/{m.group(1)}")
                if data:
                    raw.description = html_to_text(data.get("content")) or raw.description
                    raw.location = (data.get("location") or {}).get("name") or raw.location
                    raw.posted_at = parse_date(data.get("first_published") or data.get("updated_at")) or raw.posted_at
                    raw.company = data.get("company_name") or raw.company
                    raw.data_quality = "full"
                elif data is None:
                    raw.status = "expired"
        elif ats[0] == "lever":
            m = re.search(r"jobs\.lever\.co/[^/]+/([0-9a-f-]{20,})", raw.url)
            if m:
                data = LeverConnector().get_json(f"https://api.lever.co/v0/postings/{ats[1]}/{m.group(1)}")
                if data:
                    raw.description = "\n".join(filter(None, [data.get("descriptionPlain"), *[f"{l.get('text')}:\n{html_to_text(l.get('content'))}" for l in data.get("lists") or []]]))
                    raw.posted_at = parse_date(data.get("createdAt")) or raw.posted_at
                    raw.data_quality = "full"
                elif data is None:
                    raw.status = "expired"
    except SourceError as exc:
        log.info("Enriquecimento ATS falhou: %s", exc)


def run_search(db: Session, user_id: int, search_profile_id: int | None = None, trigger: str = "manual",
               overrides: dict[str, Any] | None = None, notify: bool = True) -> SearchHistory:
    user = db.get(User, user_id)
    if user is None:
        raise ValueError("Usuário não encontrado")
    sp = db.get(SearchProfile, search_profile_id) if search_profile_id else None
    if sp is not None and sp.user_id != user_id:
        raise PermissionError("Perfil de busca de outro usuário")
    professional = db.scalar(select(ProfessionalProfile).where(ProfessionalProfile.user_id == user_id))
    plan = build_plan(professional, sp, overrides)
    history = SearchHistory(user_id=user_id, search_profile_id=sp.id if sp else None, trigger=trigger, status="running",
                            params={"titles": plan.titles, "keywords": plan.keywords, "locations": plan.locations,
                                    "remote_only": plan.remote_only, "international": plan.international, "companies": plan.companies},
                            errors=[])
    db.add(history)
    db.commit()

    if not plan.titles and not plan.keywords:
        history.status, history.finished_at = "failed", datetime.now(timezone.utc)
        history.errors = [{"source": "perfil", "message": "Cadastre ao menos um cargo desejado ou palavra-chave."}]
        db.commit()
        return history

    profile = profile_dict(db, user_id)
    weights = user_weights(db, user_id)
    only = (overrides or {}).get("sources") or (sp.source_keys if sp and sp.source_keys else None)
    connectors = select_connectors(db, user_id, plan, profile, only)
    settings_map = user_source_settings(db, user_id)
    discovered = discovered_ats_tokens(db)

    # --- preparar trabalhos por fonte
    jobs_to_run: list[tuple[JobSourceConnector, list[QuerySpec], SourceContext, int | None, str]] = []
    site_conns: list[SiteSearchConnector] = []
    status_updates: dict[str, tuple[str, str | None]] = {}
    for conn in connectors:
        st = settings_map.get(conn.key)
        ctx = SourceContext(user_id=user_id, credentials=source_credentials(db, user_id, conn), config=dict(st.config or {}) if st else {},
                            discovered_ats=discovered)
        if plan.companies and conn.kind == "ats":
            ctx.config["companies"] = list(dict.fromkeys(plan.companies + list(ctx.config.get("companies") or [])))
        ok, msg = conn.check_configured(ctx)
        if not ok:
            status_updates[conn.key] = ("not_configured", msg)
            continue
        if isinstance(conn, SiteSearchConnector):
            site_conns.append(conn)
            continue
        quota = (st.daily_quota if st and st.daily_quota else conn.daily_quota)
        left = None if quota is None else max(0, quota - queries_today(db, user_id, conn.key))
        jobs_to_run.append((conn, conn.build_queries(plan, ctx), ctx, left, conn.key))

    if site_conns:
        ctx = SourceContext(user_id=user_id, credentials=source_credentials(db, user_id, site_conns[0]),
                            config=dict((settings_map.get("serpapi") or settings_map.get("google_cse")).config or {})
                            if (settings_map.get("serpapi") or settings_map.get("google_cse")) else {})
        try:
            provider, _ = pick_provider(ctx)
            st = settings_map.get(provider.key)
            quota = (st.daily_quota if st and st.daily_quota else provider.daily_quota)
            left = None if quota is None else max(0, quota - queries_today(db, user_id, provider.key))
            specs = group_site_specs(site_conns, plan)
            jobs_to_run.append((site_conns[0], specs, ctx, left, provider.key))
        except SourceNotConfigured as exc:
            for c in site_conns:
                status_updates[c.key] = ("not_configured", str(exc))

    # --- executar em paralelo (cada fonte sequencial internamente, respeitando seus limites)
    outcomes: list[SourceOutcome] = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = {pool.submit(_run_specs, conn, specs, ctx, left, key): (conn, key) for conn, specs, ctx, left, key in jobs_to_run}
        for fut in as_completed(futures):
            outcomes.append(fut.result())

    # --- registrar consultas/erros
    now = datetime.now(timezone.utc)
    raw_jobs: list[RawJob] = []
    for oc in outcomes:
        for q in oc.queries:
            db.add(SearchQuery(history_id=history.id, user_id=user_id, source_key=oc.key, query=q["query"][:2000], location=q.get("location"),
                               results=q.get("results", 0), status=q.get("status", "ok"), error=q.get("error"), duration_ms=q.get("ms", 0)))
        if oc.error:
            history.errors = list(history.errors or []) + [{"source": oc.key, "message": oc.error}]
        raw_jobs.extend(oc.jobs)
        status_updates[oc.key] = ("ok" if oc.status == "ok" else oc.status, oc.error)
        if oc.key in ("serpapi", "google_cse"):
            for c in site_conns:
                status_updates[c.key] = status_updates[oc.key]
    for key, (status, err) in status_updates.items():
        st = settings_map.get(key)
        if st is None:
            st = UserSourceSetting(user_id=user_id, source_key=key, enabled=True, config={})
            db.add(st)
            settings_map[key] = st
        st.status, st.last_error = status, (err[:1000] if err else None)
        if status != "not_configured":
            st.last_run_at = now

    # --- enriquecer resultados de busca que apontam para ATS públicos (limitado)
    for raw in [r for r in raw_jobs if r.raw.get("ats")][:15]:
        _enrich_from_ats(raw)

    # --- salvar com deduplicação + matching
    seen_job_ids: set[int] = set()
    new_matches: list[JobMatch] = []
    dup = 0
    for raw in raw_jobs:
        try:
            with db.begin_nested():
                job, state = upsert_job(db, raw)
        except Exception:
            log.exception("Falha ao salvar vaga de %s", raw.source_key)
            continue
        if job is None:
            continue
        if job.id in seen_job_ids or state == "duplicate":
            dup += 1
        if job.id in seen_job_ids:
            continue
        seen_job_ids.add(job.id)
        match, created = upsert_match(db, user_id, job, profile, weights, search_profile_id=sp.id if sp else None, history_id=history.id)
        if created:
            new_matches.append(match)
    db.commit()

    # --- IA nas melhores vagas novas (controle de custo)
    client = llm_for_user(db, user_id)
    if client:
        candidates = sorted([m for m in new_matches if not m.excluded and m.rule_score >= settings.ai_min_rule_score], key=lambda m: -m.rule_score)
        from app.models import Job

        for m in candidates[: settings.ai_max_jobs_per_run]:
            job = db.get(Job, m.job_id)
            if job:
                apply_ai(db, client, m, job, profile, weights)
        db.commit()

    history.total_fetched = len(raw_jobs)
    history.total_new = len(new_matches)
    history.total_duplicates = dup
    history.total_matched = sum(1 for m in new_matches if not m.excluded and m.score >= 60)
    history.finished_at = datetime.now(timezone.utc)
    errors = history.errors or []
    history.status = "success" if not errors else ("partial" if raw_jobs or len(errors) < len(jobs_to_run) else "failed")
    if not jobs_to_run:
        history.status = "failed"
        history.errors = errors + [{"source": "fontes", "message": "Nenhuma fonte ativa e configurada para esta pesquisa."}]
    if sp is not None:
        sp.last_run_at = history.started_at
        sp.next_run_at = compute_next_run(sp, datetime.now(timezone.utc), user.timezone)
    db.commit()

    if notify and new_matches:
        try:
            notify_matches(db, user_id, [m.id for m in new_matches])
        except Exception:
            log.exception("Falha ao enviar notificações")
    log.info("Pesquisa %s: %s coletadas, %s novas, %s duplicadas, status %s", history.id, len(raw_jobs), len(new_matches), dup, history.status)
    return history
