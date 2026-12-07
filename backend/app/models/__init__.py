"""Modelos do banco de dados (SQLAlchemy 2.0)."""
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base

JSONType = JSON().with_variant(JSONB(), "postgresql")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class User(TimestampMixin, Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(160))
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    # LGPD: registro do consentimento para tratamento de dados
    consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    timezone: Mapped[str] = mapped_column(String(64), default="America/Sao_Paulo")

    preferences: Mapped["UserPreferences"] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")


class UserPreferences(TimestampMixin, Base):
    __tablename__ = "user_preferences"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    theme: Mapped[str] = mapped_column(String(16), default="system")
    # Pesos do matching (configuráveis)
    match_weights: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    # Regras de alerta: {"channels": [...], "min_score": 80, "companies": [], "remote_only": false, "all_jobs": false}
    notification_rules: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    telegram_chat_id: Mapped[str | None] = mapped_column(String(64))
    notification_email: Mapped[str | None] = mapped_column(String(255))
    favorite_companies: Mapped[list[str]] = mapped_column(JSONType, default=list)
    blocked_companies: Mapped[list[str]] = mapped_column(JSONType, default=list)
    weekly_report_enabled: Mapped[bool] = mapped_column(Boolean, default=True)

    user: Mapped[User] = relationship(back_populates="preferences")


class IntegrationCredential(TimestampMixin, Base):
    """Credenciais de APIs por usuário, criptografadas (Fernet)."""

    __tablename__ = "integration_credentials"
    __table_args__ = (UniqueConstraint("user_id", "provider"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(64))
    encrypted_data: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), default="unknown")
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)


class ProfessionalProfile(TimestampMixin, Base):
    __tablename__ = "professional_profiles"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    full_name: Mapped[str | None] = mapped_column(String(160))
    current_title: Mapped[str | None] = mapped_column(String(160))
    desired_titles: Mapped[list[str]] = mapped_column(JSONType, default=list)
    area: Mapped[str | None] = mapped_column(String(160))
    seniority: Mapped[str | None] = mapped_column(String(32))
    years_experience: Mapped[float | None] = mapped_column(Float)
    education: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, default=list)
    education_level: Mapped[str | None] = mapped_column(String(32))
    courses: Mapped[list[str]] = mapped_column(JSONType, default=list)
    certifications: Mapped[list[str]] = mapped_column(JSONType, default=list)
    experiences: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, default=list)
    activities: Mapped[list[str]] = mapped_column(JSONType, default=list)
    technical_skills: Mapped[list[str]] = mapped_column(JSONType, default=list)
    soft_skills: Mapped[list[str]] = mapped_column(JSONType, default=list)
    languages: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, default=list)
    tools: Mapped[list[str]] = mapped_column(JSONType, default=list)
    summary: Mapped[str | None] = mapped_column(Text)
    # Preferências
    salary_min: Mapped[float | None] = mapped_column(Float)
    salary_ideal: Mapped[float | None] = mapped_column(Float)
    salary_currency: Mapped[str] = mapped_column(String(8), default="BRL")
    work_modes: Mapped[list[str]] = mapped_column(JSONType, default=list)  # remote/hybrid/onsite
    city: Mapped[str | None] = mapped_column(String(120))
    state: Mapped[str | None] = mapped_column(String(60))
    country: Mapped[str | None] = mapped_column(String(60), default="Brasil")
    max_commute_km: Mapped[int | None] = mapped_column(Integer)
    travel_available: Mapped[bool] = mapped_column(Boolean, default=False)
    relocation_available: Mapped[bool] = mapped_column(Boolean, default=False)
    contract_types: Mapped[list[str]] = mapped_column(JSONType, default=list)  # clt/pj/temporario/estagio/freelancer
    keywords_required: Mapped[list[str]] = mapped_column(JSONType, default=list)
    keywords_desired: Mapped[list[str]] = mapped_column(JSONType, default=list)
    keywords_excluded: Mapped[list[str]] = mapped_column(JSONType, default=list)


class Resume(TimestampMixin, Base):
    __tablename__ = "resumes"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(120))
    text: Mapped[str] = mapped_column(Text)
    parsed: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    parser: Mapped[str] = mapped_column(String(32), default="rules")  # rules | ai
    is_primary: Mapped[bool] = mapped_column(Boolean, default=True)


class SearchProfile(TimestampMixin, Base):
    """Perfil de busca: o que pesquisar, onde e com que frequência."""

    __tablename__ = "search_profiles"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    titles: Mapped[list[str]] = mapped_column(JSONType, default=list)
    keywords: Mapped[list[str]] = mapped_column(JSONType, default=list)
    locations: Mapped[list[str]] = mapped_column(JSONType, default=list)
    remote_only: Mapped[bool] = mapped_column(Boolean, default=False)
    international: Mapped[bool] = mapped_column(Boolean, default=False)
    companies: Mapped[list[str]] = mapped_column(JSONType, default=list)
    source_keys: Mapped[list[str]] = mapped_column(JSONType, default=list)  # vazio = todas ativas
    max_queries_per_source: Mapped[int] = mapped_column(Integer, default=4)
    # Agendamento
    schedule_type: Mapped[str] = mapped_column(String(16), default="interval")  # interval | times | manual
    interval_minutes: Mapped[int] = mapped_column(Integer, default=360)
    schedule_times: Mapped[list[str]] = mapped_column(JSONType, default=list)  # ["08:00", "18:00"]
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)


class JobSource(TimestampMixin, Base):
    """Catálogo de fontes (global)."""

    __tablename__ = "job_sources"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(32))  # api | feed | ats | search_engine | search_site
    region: Mapped[str] = mapped_column(String(16), default="global")
    requires_credentials: Mapped[bool] = mapped_column(Boolean, default=False)
    credential_provider: Mapped[str | None] = mapped_column(String(64))
    paid: Mapped[str | None] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    terms_note: Mapped[str | None] = mapped_column(Text)
    default_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    rate_limit_per_minute: Mapped[int] = mapped_column(Integer, default=30)
    daily_quota: Mapped[int | None] = mapped_column(Integer)


class UserSourceSetting(TimestampMixin, Base):
    __tablename__ = "user_source_settings"
    __table_args__ = (UniqueConstraint("user_id", "source_key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    source_key: Mapped[str] = mapped_column(String(64))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    config: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    daily_quota: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(32), default="unknown")  # ok | error | not_configured | unknown
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)


class SearchHistory(Base):
    """Cada execução de pesquisa (manual ou agendada)."""

    __tablename__ = "search_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    search_profile_id: Mapped[int | None] = mapped_column(ForeignKey("search_profiles.id", ondelete="SET NULL"), index=True)
    trigger: Mapped[str] = mapped_column(String(16), default="manual")  # manual | scheduled
    status: Mapped[str] = mapped_column(String(16), default="running")  # running | success | partial | failed
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    params: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    total_fetched: Mapped[int] = mapped_column(Integer, default=0)
    total_new: Mapped[int] = mapped_column(Integer, default=0)
    total_duplicates: Mapped[int] = mapped_column(Integer, default=0)
    total_matched: Mapped[int] = mapped_column(Integer, default=0)
    errors: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, default=list)


class SearchQuery(Base):
    """Consulta enviada a uma fonte durante uma execução (auditoria + cotas)."""

    __tablename__ = "search_queries"
    id: Mapped[int] = mapped_column(primary_key=True)
    history_id: Mapped[int] = mapped_column(ForeignKey("search_history.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    source_key: Mapped[str] = mapped_column(String(64), index=True)
    query: Mapped[str] = mapped_column(Text)
    location: Mapped[str | None] = mapped_column(String(160))
    results: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(16), default="ok")
    error: Mapped[str | None] = mapped_column(Text)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class Company(TimestampMixin, Base):
    __tablename__ = "companies"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    normalized_name: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    website: Mapped[str | None] = mapped_column(String(500))
    careers_url: Mapped[str | None] = mapped_column(String(500))
    ats: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)  # {"greenhouse": "token"}


class Job(TimestampMixin, Base):
    """Vaga real coletada de uma fonte. Campos ausentes ficam NULL (nunca inventados)."""

    __tablename__ = "jobs"
    __table_args__ = (
        UniqueConstraint("source_key", "external_id", name="uq_job_source_external"),
        Index("ix_jobs_fingerprint", "fingerprint"),
        Index("ix_jobs_canonical_url", "canonical_url"),
        Index("ix_jobs_posted_at", "posted_at"),
        Index("ix_jobs_status", "status"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    source_key: Mapped[str] = mapped_column(String(64), index=True)
    source_name: Mapped[str] = mapped_column(String(120))
    via: Mapped[str | None] = mapped_column(String(160))  # plataforma original (ex.: LinkedIn via Google)
    external_id: Mapped[str] = mapped_column(String(255))
    title: Mapped[str] = mapped_column(String(500))
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id", ondelete="SET NULL"), index=True)
    company_name: Mapped[str | None] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    requirements: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)  # {"required": [...], "desirable": [...]}
    location: Mapped[str | None] = mapped_column(String(255))
    city: Mapped[str | None] = mapped_column(String(120))
    state: Mapped[str | None] = mapped_column(String(60))
    country: Mapped[str | None] = mapped_column(String(80))
    work_mode: Mapped[str | None] = mapped_column(String(16), index=True)  # remote | hybrid | onsite
    contract_type: Mapped[str | None] = mapped_column(String(32))
    seniority: Mapped[str | None] = mapped_column(String(32))
    salary_min: Mapped[float | None] = mapped_column(Float)
    salary_max: Mapped[float | None] = mapped_column(Float)
    salary_currency: Mapped[str | None] = mapped_column(String(8))
    salary_period: Mapped[str | None] = mapped_column(String(16))  # month | year | hour
    salary_text: Mapped[str | None] = mapped_column(String(255))
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    discovered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    url: Mapped[str] = mapped_column(String(1000))
    canonical_url: Mapped[str] = mapped_column(String(1000))
    apply_url: Mapped[str | None] = mapped_column(String(1000))
    status: Mapped[str] = mapped_column(String(16), default="active")  # active | expired | unknown
    fingerprint: Mapped[str] = mapped_column(String(64))
    duplicate_of_id: Mapped[int | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"))
    is_republished: Mapped[bool] = mapped_column(Boolean, default=False)
    tags: Mapped[list[str]] = mapped_column(JSONType, default=list)
    raw: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    data_quality: Mapped[str] = mapped_column(String(16), default="full")  # full | partial (só snippet de busca)


class JobMatch(TimestampMixin, Base):
    __tablename__ = "job_matches"
    __table_args__ = (
        UniqueConstraint("user_id", "job_id", name="uq_match_user_job"),
        Index("ix_match_user_score", "user_id", "score"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    search_profile_id: Mapped[int | None] = mapped_column(ForeignKey("search_profiles.id", ondelete="SET NULL"))
    history_id: Mapped[int | None] = mapped_column(ForeignKey("search_history.id", ondelete="SET NULL"))
    score: Mapped[int] = mapped_column(Integer, default=0)
    rule_score: Mapped[int] = mapped_column(Integer, default=0)
    ai_score: Mapped[int | None] = mapped_column(Integer)
    breakdown: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    analysis: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    explanation: Mapped[str | None] = mapped_column(Text)
    excluded: Mapped[bool] = mapped_column(Boolean, default=False)
    excluded_reason: Mapped[str | None] = mapped_column(String(255))
    is_new: Mapped[bool] = mapped_column(Boolean, default=True)
    seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(32), default="encontrada")
    # Histórico de compatibilidade: [{"at": iso, "score": 80, "reason": "rescore"}]
    score_history: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, default=list)


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (UniqueConstraint("user_id", "job_id", "channel", name="uq_notification_once"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    job_id: Mapped[int | None] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"))
    channel: Mapped[str] = mapped_column(String(16))  # in_app | email | telegram
    kind: Mapped[str] = mapped_column(String(32), default="new_job")
    title: Mapped[str] = mapped_column(String(255))
    body: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(16), default="sent")  # sent | failed | pending
    error: Mapped[str | None] = mapped_column(Text)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class Application(TimestampMixin, Base):
    __tablename__ = "applications"
    __table_args__ = (UniqueConstraint("user_id", "job_id", name="uq_application_user_job"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(32), default="encontrada")
    notes: Mapped[str | None] = mapped_column(Text)
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    contacts: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, default=list)


class ApplicationEvent(Base):
    """Histórico: mudanças de status, etapas do processo, observações e lembretes."""

    __tablename__ = "application_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(16))  # status | stage | note | reminder
    title: Mapped[str] = mapped_column(String(255))
    details: Mapped[str | None] = mapped_column(Text)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    done: Mapped[bool] = mapped_column(Boolean, default=False)
    reminder_sent: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
