from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.security import mask_secret
from app.db.session import SessionLocal, get_db
from app.models import IntegrationCredential, User, UserPreferences
from app.schemas import CredentialIn, PreferencesIn
from app.services.credentials import get_credentials, save_credentials
from app.services.llm.client import LLMClient, LLMError
from app.services.matching.engine import DEFAULT_WEIGHTS, DIMENSION_LABELS
from app.services.matching.service import rescore_user
from app.services.notifier import DEFAULT_RULES, NotifyError, send_email, send_telegram
from app.services.sources.base import SourceContext, SourceError
from app.services.sources.registry import CREDENTIAL_PROVIDERS, SECRET_FIELDS
from app.services.sources.web_search import GoogleCSEProvider, SerpApiProvider

router = APIRouter(prefix="/api/settings", tags=["configurações"])


def _prefs(db: Session, user: User) -> UserPreferences:
    prefs = db.scalar(select(UserPreferences).where(UserPreferences.user_id == user.id))
    if prefs is None:
        prefs = UserPreferences(user_id=user.id, match_weights={}, notification_rules=dict(DEFAULT_RULES), favorite_companies=[], blocked_companies=[])
        db.add(prefs)
        db.commit()
    return prefs


@router.get("/integrations")
def integrations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = {r.provider: r for r in db.scalars(select(IntegrationCredential).where(IntegrationCredential.user_id == user.id)).all()}
    out = []
    for key, meta in CREDENTIAL_PROVIDERS.items():
        creds = get_credentials(db, user.id, key)
        values = {f: (mask_secret(str(creds.get(f))) if f in SECRET_FIELDS and creds.get(f) else creds.get(f)) for f in meta["fields"]}
        row = rows.get(key)
        configured = any(creds.get(f) for f in meta["fields"] if f in SECRET_FIELDS) or (key == "smtp" and bool(creds.get("host")))
        out.append({"provider": key, **meta, "values": values, "configured": configured, "status": row.status if row else ("env" if configured else "not_configured"),
                    "last_checked_at": row.last_checked_at if row else None, "last_error": row.last_error if row else None,
                    "from_env": configured and row is None})
    return out


@router.put("/integrations/{provider}")
def save_integration(provider: str, data: CredentialIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    meta = CREDENTIAL_PROVIDERS.get(provider)
    if not meta:
        raise HTTPException(404, "Integração desconhecida")
    clean = {k: (str(v).strip()[:500] if v is not None else None) for k, v in data.values.items() if k in meta["fields"]}
    if provider == "ai" and clean.get("provider") and clean["provider"] not in ("anthropic", "openai", "openai_compatible"):
        raise HTTPException(422, "Provedor de IA deve ser anthropic, openai ou openai_compatible")
    save_credentials(db, user.id, provider, clean)
    return {"ok": True}


@router.delete("/integrations/{provider}")
def delete_integration(provider: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = db.scalar(select(IntegrationCredential).where(IntegrationCredential.user_id == user.id, IntegrationCredential.provider == provider))
    if row:
        db.delete(row)
        db.commit()
    return {"ok": True}


@router.post("/integrations/{provider}/test")
def test_integration(provider: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    creds = get_credentials(db, user.id, provider)
    prefs = _prefs(db, user)
    ok, message = False, ""
    try:
        if provider in ("serpapi", "google_cse"):
            conn = SerpApiProvider() if provider == "serpapi" else GoogleCSEProvider()
            hits = conn.web_search('"analista de dados" site:linkedin.com/jobs/view', SourceContext(user_id=user.id, credentials=creds))
            ok, message = True, f"Conexão OK ({len(hits)} resultados de teste)."
        elif provider == "ai":
            client = LLMClient.from_credentials(creds)
            if not client:
                raise LLMError("Informe provedor e chave da IA.")
            data = client.complete_json("Responda apenas JSON.", 'Retorne {"ok": true}', max_tokens=50)
            ok, message = bool(data.get("ok")), f"IA respondeu corretamente ({client.provider}/{client.model})."
        elif provider == "telegram":
            send_telegram(creds, prefs.telegram_chat_id, "✅ JobFinder AI conectado ao Telegram.")
            ok, message = True, "Mensagem de teste enviada."
        elif provider == "smtp":
            send_email(creds, prefs.notification_email or user.email, "JobFinder AI — teste de e-mail", "Seu e-mail está configurado corretamente.")
            ok, message = True, "E-mail de teste enviado."
        elif provider in ("adzuna", "jooble"):
            from app.services.sources.registry import REGISTRY
            from app.services.sources.base import QuerySpec

            jobs = REGISTRY[provider].search(QuerySpec(text="analista", country="br"), SourceContext(user_id=user.id, credentials=creds))
            ok, message = True, f"Conexão OK ({len(jobs)} vagas de teste)."
        else:
            raise HTTPException(404, "Integração desconhecida")
    except (SourceError, LLMError, NotifyError) as exc:
        ok, message = False, str(exc)
    row = db.scalar(select(IntegrationCredential).where(IntegrationCredential.user_id == user.id, IntegrationCredential.provider == provider))
    if row:
        row.status, row.last_error, row.last_checked_at = ("ok" if ok else "error"), (None if ok else message[:1000]), datetime.now(timezone.utc)
        db.commit()
    return {"ok": ok, "message": message}


@router.get("/preferences")
def get_preferences(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = _prefs(db, user)
    return {"theme": p.theme, "match_weights": {**DEFAULT_WEIGHTS, **(p.match_weights or {})}, "default_weights": DEFAULT_WEIGHTS,
            "weight_labels": DIMENSION_LABELS, "notification_rules": {**DEFAULT_RULES, **(p.notification_rules or {})},
            "telegram_chat_id": p.telegram_chat_id, "notification_email": p.notification_email, "favorite_companies": p.favorite_companies or [],
            "blocked_companies": p.blocked_companies or [], "weekly_report_enabled": p.weekly_report_enabled}


def _rescore(user_id: int) -> None:
    with SessionLocal() as db:
        rescore_user(db, user_id)


@router.put("/preferences")
def save_preferences(data: PreferencesIn, background: BackgroundTasks, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = _prefs(db, user)
    values = data.model_dump(exclude_unset=True)
    needs_rescore = "match_weights" in values or "blocked_companies" in values
    if "notification_rules" in values and values["notification_rules"] is not None:
        r = values["notification_rules"]
        rules = {**DEFAULT_RULES, **(p.notification_rules or {})}
        rules["channels"] = [c for c in r.get("channels", rules["channels"]) if c in ("in_app", "email", "telegram")]
        rules["min_score"] = max(0, min(100, int(r.get("min_score", rules["min_score"]))))
        rules["all_jobs"] = bool(r.get("all_jobs", rules["all_jobs"]))
        rules["remote_only"] = bool(r.get("remote_only", rules["remote_only"]))
        rules["companies"] = [str(c)[:100] for c in r.get("companies", rules["companies"])][:50]
        values["notification_rules"] = rules
    for list_key in ("favorite_companies", "blocked_companies"):
        if values.get(list_key) is not None:
            values[list_key] = [str(c).strip()[:120] for c in values[list_key] if str(c).strip()][:100]
    for k, v in values.items():
        if v is not None or k in ("telegram_chat_id", "notification_email"):
            setattr(p, k, v)
    db.commit()
    if needs_rescore:
        background.add_task(_rescore, user.id)
    return get_preferences(user, db)
