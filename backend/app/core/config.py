"""Configuração central lida de variáveis de ambiente (.env).

Nenhuma credencial fica no código: tudo vem do ambiente ou da tela de
Configurações (armazenado criptografado no banco).
"""
from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    app_name: str = "JobFinder AI"
    environment: str = "development"
    log_level: str = "INFO"

    database_url: str = "postgresql+psycopg://jobfinder:jobfinder@localhost:5432/jobfinder"
    redis_url: str = "redis://localhost:6379/0"

    # Segurança
    secret_key: str = Field(default="change-me-in-production-please-32chars", min_length=16)
    # Chave Fernet (base64, 32 bytes) para criptografar credenciais de integrações.
    # Se vazia, é derivada de SECRET_KEY.
    encryption_key: str = ""
    access_token_expire_minutes: int = 60 * 12
    cookie_secure: bool = False
    cors_origins: str = "http://localhost:3000"
    allow_registration: bool = True

    # Execução de tarefas: "celery" (Redis + worker + beat) ou "embedded"
    # (agendador dentro do processo da API, útil sem Docker).
    # "inline" = sem processo em segundo plano (Vercel/serverless): a pesquisa roda dentro da
    # própria requisição e o agendamento é disparado de fora em /api/cron/{tarefa}.
    task_mode: str = "celery"
    # Protege /api/cron/*: quem chama envia "Authorization: Bearer <CRON_SECRET>".
    cron_secret: str = ""
    # Vercel define VERCEL=1; em funções serverless não mantemos pool de conexões.
    vercel: str = ""
    scheduler_tick_seconds: int = 60

    # Requisições HTTP às fontes
    http_timeout_seconds: float = 20.0
    http_user_agent: str = "JobFinderAI/1.0 (+personal job search assistant)"
    link_check_enabled: bool = True

    # Chaves opcionais (fallback global; o usuário também pode cadastrar na UI)
    google_cse_api_key: str = ""
    google_cse_cx: str = ""
    serpapi_api_key: str = ""
    adzuna_app_id: str = ""
    adzuna_app_key: str = ""
    jooble_api_key: str = ""
    ai_provider: str = ""  # anthropic | openai | openai_compatible
    ai_api_key: str = ""
    ai_model: str = ""
    ai_base_url: str = ""
    telegram_bot_token: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_tls: bool = True

    # Limites do matching com IA por execução (controle de custo)
    ai_max_jobs_per_run: int = 15
    ai_min_rule_score: int = 50

    @field_validator("database_url")
    @classmethod
    def _psycopg_driver(cls, v: str) -> str:
        """Aceita a URL como o Supabase/Railway/Render fornecem (postgres:// ou postgresql://)."""
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+psycopg://" + v[len(prefix):]
        return v

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
