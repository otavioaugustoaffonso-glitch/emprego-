"""Leitura de credenciais (banco criptografado com fallback para variáveis de ambiente)."""
from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import decrypt_json, encrypt_json
from app.models import IntegrationCredential


def _env_fallback(provider: str) -> dict[str, Any]:
    s = settings
    return {
        "serpapi": {"api_key": s.serpapi_api_key},
        "google_cse": {"api_key": s.google_cse_api_key, "cx": s.google_cse_cx},
        "adzuna": {"app_id": s.adzuna_app_id, "app_key": s.adzuna_app_key},
        "jooble": {"api_key": s.jooble_api_key},
        "ai": {"provider": s.ai_provider, "api_key": s.ai_api_key, "model": s.ai_model, "base_url": s.ai_base_url},
        "telegram": {"bot_token": s.telegram_bot_token},
        "smtp": {"host": s.smtp_host, "port": s.smtp_port, "user": s.smtp_user, "password": s.smtp_password,
                 "from_email": s.smtp_from, "tls": s.smtp_tls},
    }.get(provider, {})


def get_credentials(db: Session, user_id: int | None, provider: str) -> dict[str, Any]:
    data: dict[str, Any] = {}
    if user_id is not None:
        row = db.scalar(select(IntegrationCredential).where(IntegrationCredential.user_id == user_id, IntegrationCredential.provider == provider))
        if row:
            data = decrypt_json(row.encrypted_data)
    env = {k: v for k, v in _env_fallback(provider).items() if v not in (None, "")}
    merged = {**env, **{k: v for k, v in data.items() if v not in (None, "")}}
    return merged


def save_credentials(db: Session, user_id: int, provider: str, values: dict[str, Any]) -> IntegrationCredential:
    row = db.scalar(select(IntegrationCredential).where(IntegrationCredential.user_id == user_id, IntegrationCredential.provider == provider))
    current = decrypt_json(row.encrypted_data) if row else {}
    for k, v in values.items():
        if v is None:
            continue
        if isinstance(v, str) and "••••" in v:
            continue  # valor mascarado vindo da UI: mantém o atual
        current[k] = v
    if row is None:
        row = IntegrationCredential(user_id=user_id, provider=provider, encrypted_data=encrypt_json(current), status="unknown")
        db.add(row)
    else:
        row.encrypted_data = encrypt_json(current)
        row.status = "unknown"
        row.last_error = None
    db.commit()
    return row


def source_credentials(db: Session, user_id: int | None, connector) -> dict[str, Any]:
    """Credenciais para um conector. Conectores de site recebem todas as de busca web."""
    provider = connector.credential_provider
    if provider == "web_search":
        return {"_providers": {"serpapi": get_credentials(db, user_id, "serpapi"), "google_cse": get_credentials(db, user_id, "google_cse")}}
    if provider:
        return get_credentials(db, user_id, provider)
    return {}
