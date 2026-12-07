"""Registro central de fontes. Para adicionar uma nova fonte, instancie-a aqui."""
from __future__ import annotations

from app.services.sources.aggregators import AdzunaConnector, JoobleConnector
from app.services.sources.ats import AshbyConnector, GreenhouseConnector, LeverConnector, SmartRecruitersConnector
from app.services.sources.base import JobSourceConnector
from app.services.sources.remote_boards import (
    ArbeitnowConnector,
    RemoteOKConnector,
    RemotiveConnector,
    WeWorkRemotelyConnector,
)
from app.services.sources.web_search import (
    SITE_CATALOG,
    GoogleCSEProvider,
    GoogleJobsConnector,
    SerpApiProvider,
    SiteSearchConnector,
)

_CONNECTORS: list[JobSourceConnector] = [
    GoogleJobsConnector(),
    *[SiteSearchConnector(site) for site in SITE_CATALOG],
    GreenhouseConnector(),
    LeverConnector(),
    AshbyConnector(),
    SmartRecruitersConnector(),
    AdzunaConnector(),
    JoobleConnector(),
    RemotiveConnector(),
    RemoteOKConnector(),
    WeWorkRemotelyConnector(),
    ArbeitnowConnector(),
    SerpApiProvider(),
    GoogleCSEProvider(),
]

REGISTRY: dict[str, JobSourceConnector] = {c.key: c for c in _CONNECTORS}


def get_connector(key: str) -> JobSourceConnector | None:
    return REGISTRY.get(key)


def all_connectors() -> list[JobSourceConnector]:
    return list(_CONNECTORS)


# Fontes que não executam buscas próprias (são provedores usados pelos conectores de sites)
PROVIDER_ONLY = {"serpapi", "google_cse"}

# Provedores de credenciais que a tela de Configurações exibe
CREDENTIAL_PROVIDERS: dict[str, dict] = {
    "serpapi": {"label": "SerpAPI (Google + Google Vagas)", "fields": ["api_key"], "paid": "Plano gratuito limitado; pago a partir de ~US$ 75/mês",
                "url": "https://serpapi.com/manage-api-key"},
    "google_cse": {"label": "Google Programmable Search (Custom Search JSON API)", "fields": ["api_key", "cx"],
                   "paid": "100 consultas/dia grátis; US$ 5/1.000 depois. Em descontinuação em 01/01/2027.",
                   "url": "https://developers.google.com/custom-search/v1/introduction"},
    "adzuna": {"label": "Adzuna", "fields": ["app_id", "app_key"], "paid": "Gratuito com limites", "url": "https://developer.adzuna.com/"},
    "jooble": {"label": "Jooble", "fields": ["api_key"], "paid": "Gratuito mediante cadastro", "url": "https://jooble.org/api/about"},
    "ai": {"label": "Inteligência Artificial (Anthropic, OpenAI ou compatível)", "fields": ["provider", "api_key", "model", "base_url"],
           "paid": "Cobrança por uso do provedor escolhido", "url": "https://console.anthropic.com/"},
    "telegram": {"label": "Telegram Bot", "fields": ["bot_token"], "paid": "Gratuito", "url": "https://core.telegram.org/bots#how-do-i-create-a-bot"},
    "smtp": {"label": "E-mail (SMTP)", "fields": ["host", "port", "user", "password", "from_email", "tls"], "paid": "Depende do provedor de e-mail",
             "url": ""},
}
SECRET_FIELDS = {"api_key", "app_key", "bot_token", "password"}
