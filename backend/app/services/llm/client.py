"""Cliente de LLM com provedores configuráveis.

Provedores:
- anthropic: Messages API (https://docs.anthropic.com). Modelo padrão: claude-haiku-5-5 (custo baixo).
- openai: Chat Completions (https://platform.openai.com). Informe o modelo nas Configurações.
- openai_compatible: qualquer API compatível com OpenAI (Ollama, Groq, OpenRouter, Azure...) via base_url.

Sem chave configurada, o sistema continua funcionando apenas com o matching por regras.
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

import httpx

from app.core.config import settings

log = logging.getLogger(__name__)

DEFAULT_MODELS = {"anthropic": "claude-haiku-5-5"}


class LLMError(Exception):
    pass


class LLMClient:
    def __init__(self, provider: str, api_key: str, model: str | None = None, base_url: str | None = None):
        self.provider = (provider or "").lower().strip()
        self.api_key = api_key
        self.model = model or DEFAULT_MODELS.get(self.provider, "")
        self.base_url = (base_url or "").rstrip("/")
        if self.provider not in ("anthropic", "openai", "openai_compatible"):
            raise LLMError(f"Provedor de IA desconhecido: {provider}")
        if not self.model:
            raise LLMError("Informe o modelo de IA nas Configurações.")
        if self.provider != "openai_compatible" and not api_key:
            raise LLMError("Chave da API de IA não configurada.")

    @classmethod
    def from_credentials(cls, creds: dict[str, Any] | None) -> "LLMClient | None":
        c = dict(creds or {})
        provider = c.get("provider") or settings.ai_provider
        key = c.get("api_key") or settings.ai_api_key
        if not provider or (not key and provider != "openai_compatible"):
            return None
        try:
            return cls(provider, key, c.get("model") or settings.ai_model or None, c.get("base_url") or settings.ai_base_url or None)
        except LLMError as exc:
            log.warning("IA desativada: %s", exc)
            return None

    def complete_json(self, system: str, user: str, max_tokens: int = 2000) -> dict[str, Any]:
        text = self._complete(system, user, max_tokens)
        return parse_json_response(text)

    def _complete(self, system: str, user: str, max_tokens: int) -> str:
        try:
            with httpx.Client(timeout=90) as client:
                if self.provider == "anthropic":
                    resp = client.post(
                        (self.base_url or "https://api.anthropic.com") + "/v1/messages",
                        headers={"x-api-key": self.api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                        json={"model": self.model, "max_tokens": max_tokens, "system": system,
                              "messages": [{"role": "user", "content": user}]},
                    )
                    self._raise(resp)
                    data = resp.json()
                    return "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
                base = self.base_url or "https://api.openai.com/v1"
                headers = {"content-type": "application/json"}
                if self.api_key:
                    headers["authorization"] = f"Bearer {self.api_key}"
                body = {"model": self.model, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                        "max_tokens": max_tokens}
                if self.provider == "openai":
                    body["response_format"] = {"type": "json_object"}
                resp = client.post(base + "/chat/completions", headers=headers, json=body)
                self._raise(resp)
                return resp.json()["choices"][0]["message"]["content"] or ""
        except httpx.HTTPError as exc:
            raise LLMError(f"Falha de comunicação com o provedor de IA: {exc.__class__.__name__}") from exc

    @staticmethod
    def _raise(resp: httpx.Response) -> None:
        if resp.status_code >= 400:
            try:
                msg = resp.json().get("error", {})
                msg = msg.get("message") if isinstance(msg, dict) else msg
            except Exception:
                msg = resp.text[:200]
            raise LLMError(f"IA retornou HTTP {resp.status_code}: {msg}")


def parse_json_response(text: str) -> dict[str, Any]:
    t = text.strip()
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", t, re.S)
    if m:
        t = m.group(1)
    else:
        start, end = t.find("{"), t.rfind("}")
        if start >= 0 and end > start:
            t = t[start: end + 1]
    try:
        return json.loads(t)
    except json.JSONDecodeError as exc:
        raise LLMError("A IA não retornou JSON válido") from exc
