"""Contratos e infraestrutura comum dos conectores de fontes de vagas."""
from __future__ import annotations

import json
import logging
import threading
import time
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, ClassVar

import httpx

from app.core.config import settings

log = logging.getLogger(__name__)


class SourceError(Exception):
    """Falha numa fonte. Não interrompe a pesquisa nas demais fontes."""


class SourceNotConfigured(SourceError):
    pass


class QuotaExceeded(SourceError):
    pass


@dataclass
class RawJob:
    source_key: str
    source_name: str
    external_id: str
    title: str
    url: str
    company: str | None = None
    description: str | None = None  # texto puro
    location: str | None = None
    posted_at: datetime | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str | None = None
    salary_period: str | None = None
    salary_text: str | None = None
    work_mode: str | None = None
    contract_type: str | None = None
    apply_url: str | None = None
    via: str | None = None
    tags: list[str] = field(default_factory=list)
    status: str = "active"
    data_quality: str = "full"
    expires_at: datetime | None = None
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class QuerySpec:
    """Uma consulta concreta enviada a uma fonte."""

    text: str
    location: str | None = None
    remote: bool = False
    country: str | None = None  # código ISO-2 (br, us...)
    company: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    def label(self) -> str:
        parts = [self.text]
        if self.location:
            parts.append(f"@ {self.location}")
        if self.remote:
            parts.append("[remoto]")
        return " ".join(parts)


@dataclass
class QueryPlan:
    """Plano de pesquisa gerado a partir do perfil (ver services/queries.py)."""

    titles: list[str]
    keywords: list[str]
    locations: list[str]
    remote_only: bool = False
    international: bool = False
    companies: list[str] = field(default_factory=list)
    excluded_keywords: list[str] = field(default_factory=list)
    max_queries: int = 4
    country_code: str = "br"

    def terms(self) -> list[str]:
        return [t for t in self.titles + self.keywords if t]


@dataclass
class SourceContext:
    user_id: int | None
    credentials: dict[str, Any] = field(default_factory=dict)
    config: dict[str, Any] = field(default_factory=dict)
    discovered_ats: dict[str, list[str]] = field(default_factory=dict)  # {"greenhouse": ["token"]}


# ----------------------------------------------------------------- cache e limites
class _TTLCache:
    """Cache em memória (por processo) com fallback opcional para Redis."""

    def __init__(self) -> None:
        self._data: dict[str, tuple[float, Any]] = {}
        self._lock = threading.Lock()
        self._redis = None
        try:
            import redis

            client = redis.Redis.from_url(settings.redis_url, socket_connect_timeout=0.5, socket_timeout=1)
            client.ping()
            self._redis = client
        except Exception:  # Redis é opcional
            self._redis = None

    def get(self, key: str) -> Any | None:
        if self._redis is not None:
            try:
                value = self._redis.get("jfcache:" + key)
                return json.loads(value) if value else None
            except Exception:
                pass
        with self._lock:
            item = self._data.get(key)
            if item and item[0] > time.time():
                return item[1]
            self._data.pop(key, None)
        return None

    def set(self, key: str, value: Any, ttl: int) -> None:
        if self._redis is not None:
            try:
                self._redis.setex("jfcache:" + key, ttl, json.dumps(value, default=str))
                return
            except Exception:
                pass
        with self._lock:
            self._data[key] = (time.time() + ttl, value)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()
        if self._redis is not None:
            try:
                for k in self._redis.scan_iter("jfcache:*"):
                    self._redis.delete(k)
            except Exception:
                pass


cache = _TTLCache()


class _RateLimiter:
    """Intervalo mínimo entre requisições por fonte (por processo)."""

    def __init__(self) -> None:
        self._last: dict[str, float] = {}
        self._lock = threading.Lock()

    def wait(self, key: str, per_minute: int) -> None:
        if per_minute <= 0:
            return
        interval = 60.0 / per_minute
        with self._lock:
            now = time.monotonic()
            wait_for = self._last.get(key, 0) + interval - now
            self._last[key] = max(now, self._last.get(key, 0) + interval)
        if wait_for > 0:
            time.sleep(min(wait_for, 10))


rate_limiter = _RateLimiter()


def http_client() -> httpx.Client:
    return httpx.Client(
        timeout=settings.http_timeout_seconds,
        headers={"User-Agent": settings.http_user_agent, "Accept": "application/json, text/xml;q=0.9, */*;q=0.8"},
        follow_redirects=True,
    )


class JobSourceConnector(ABC):
    """Interface de um conector. Para adicionar uma fonte: herde, preencha os
    metadados e registre em services/sources/registry.py."""

    key: ClassVar[str]
    name: ClassVar[str]
    kind: ClassVar[str] = "api"  # api | feed | ats | search_engine | search_site
    region: ClassVar[str] = "global"
    requires_credentials: ClassVar[bool] = False
    credential_provider: ClassVar[str | None] = None
    paid: ClassVar[str | None] = None
    description: ClassVar[str] = ""
    terms_note: ClassVar[str] = ""
    default_enabled: ClassVar[bool] = True
    rate_limit_per_minute: ClassVar[int] = 30
    daily_quota: ClassVar[int | None] = None
    cache_ttl: ClassVar[int] = 1800

    def check_configured(self, ctx: SourceContext) -> tuple[bool, str]:
        return True, "ok"

    @abstractmethod
    def build_queries(self, plan: QueryPlan, ctx: SourceContext) -> list[QuerySpec]:
        ...

    @abstractmethod
    def search(self, spec: QuerySpec, ctx: SourceContext) -> list[RawJob]:
        ...

    # utilitário para conectores
    def get_json(self, url: str, *, params: dict | None = None, method: str = "GET", json_body: Any = None,
                 cache_key: str | None = None, ttl: int | None = None, headers: dict | None = None) -> Any:
        ck = cache_key or (f"{self.key}:{method}:{url}:{json.dumps(params, sort_keys=True, default=str)}" if method == "GET" else None)
        if ck:
            cached = cache.get(ck)
            if cached is not None:
                return cached
        rate_limiter.wait(self.key, self.rate_limit_per_minute)
        try:
            with http_client() as client:
                resp = client.request(method, url, params=params, json=json_body, headers=headers)
        except httpx.HTTPError as exc:
            raise SourceError(f"Falha de rede em {self.name}: {exc.__class__.__name__}") from exc
        if resp.status_code == 429:
            raise QuotaExceeded(f"{self.name}: limite de requisições atingido (HTTP 429)")
        if resp.status_code in (401, 403):
            raise SourceError(f"{self.name}: acesso negado (HTTP {resp.status_code}). Verifique a credencial.")
        if resp.status_code == 404:
            return None
        if resp.status_code >= 400:
            raise SourceError(f"{self.name}: HTTP {resp.status_code} - {resp.text[:200]}")
        ctype = resp.headers.get("content-type", "")
        data: Any = resp.json() if "json" in ctype or resp.text[:1] in "[{" else resp.text
        if ck:
            cache.set(ck, data, ttl or self.cache_ttl)
        return data

    def metadata(self) -> dict[str, Any]:
        return {
            "key": self.key, "name": self.name, "kind": self.kind, "region": self.region,
            "requires_credentials": self.requires_credentials, "credential_provider": self.credential_provider,
            "paid": self.paid, "description": self.description, "terms_note": self.terms_note,
            "default_enabled": self.default_enabled, "rate_limit_per_minute": self.rate_limit_per_minute,
            "daily_quota": self.daily_quota,
        }


def raw_to_dict(job: RawJob) -> dict[str, Any]:
    d = asdict(job)
    for k in ("posted_at", "expires_at"):
        if d.get(k):
            d[k] = d[k].isoformat()
    return d


def relevant(text: str, terms: list[str]) -> bool:
    """Filtro local para feeds sem busca: algum termo (todas as palavras) presente no texto."""
    from app.services.normalize import norm

    t = norm(text)
    for term in terms:
        words = [w for w in norm(term).split() if len(w) > 1 and w not in ("de", "da", "do", "e", "em", "of", "and")]
        if words and all(w in t for w in words):
            return True
    return False
