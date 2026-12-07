"""Schemas Pydantic (validação de entrada/saída da API)."""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

Str120 = Field(default=None, max_length=120)
WorkMode = Literal["remote", "hybrid", "onsite"]
Contract = Literal["clt", "pj", "temporario", "estagio", "freelancer"]
APPLICATION_STATUSES = ["encontrada", "interessante", "quero_candidatar", "candidatura_realizada", "entrevista", "aprovado", "reprovado", "descartado"]
AppStatus = Literal["encontrada", "interessante", "quero_candidatar", "candidatura_realizada", "entrevista", "aprovado", "reprovado", "descartado"]


def _clean_list(values: list[str] | None, max_items: int = 60, max_len: int = 120) -> list[str]:
    out = []
    for v in values or []:
        if not isinstance(v, str):
            continue
        v = v.strip()[:max_len]
        if v and v not in out:
            out.append(v)
    return out[:max_items]


class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    consent: bool

    @field_validator("password")
    @classmethod
    def strong(cls, v: str) -> str:
        if not (re.search(r"[A-Za-z]", v) and re.search(r"\d", v)):
            raise ValueError("A senha deve conter letras e números.")
        return v

    @field_validator("consent")
    @classmethod
    def must_consent(cls, v: bool) -> bool:
        if not v:
            raise ValueError("É necessário aceitar a política de privacidade (LGPD).")
        return v


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    email: str
    timezone: str
    is_admin: bool
    created_at: datetime


class UserUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    timezone: str | None = Field(default=None, max_length=64)


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class LanguageItem(BaseModel):
    name: str = Field(max_length=40)
    level: str = Field(default="intermediário", max_length=30)


class ProfileIn(BaseModel):
    full_name: str | None = Field(default=None, max_length=160)
    current_title: str | None = Field(default=None, max_length=160)
    desired_titles: list[str] = []
    area: str | None = Field(default=None, max_length=160)
    seniority: str | None = Field(default=None, max_length=32)
    years_experience: float | None = Field(default=None, ge=0, le=60)
    education: list[dict[str, Any]] = []
    education_level: str | None = Field(default=None, max_length=32)
    courses: list[str] = []
    certifications: list[str] = []
    experiences: list[dict[str, Any]] = []
    activities: list[str] = []
    technical_skills: list[str] = []
    soft_skills: list[str] = []
    languages: list[LanguageItem] = []
    tools: list[str] = []
    summary: str | None = Field(default=None, max_length=5000)
    salary_min: float | None = Field(default=None, ge=0)
    salary_ideal: float | None = Field(default=None, ge=0)
    salary_currency: str = Field(default="BRL", max_length=8)
    work_modes: list[WorkMode] = []
    city: str | None = Field(default=None, max_length=120)
    state: str | None = Field(default=None, max_length=60)
    country: str | None = Field(default="Brasil", max_length=60)
    max_commute_km: int | None = Field(default=None, ge=0, le=5000)
    travel_available: bool = False
    relocation_available: bool = False
    contract_types: list[Contract] = []
    keywords_required: list[str] = []
    keywords_desired: list[str] = []
    keywords_excluded: list[str] = []

    @field_validator("desired_titles", "courses", "certifications", "activities", "technical_skills", "soft_skills", "tools",
                     "keywords_required", "keywords_desired", "keywords_excluded")
    @classmethod
    def clean(cls, v: list[str]) -> list[str]:
        return _clean_list(v, max_len=300)

    @field_validator("experiences", "education")
    @classmethod
    def limit(cls, v: list[dict]) -> list[dict]:
        return [{k: (str(val)[:2000] if val is not None else None) for k, val in item.items()} for item in v[:30] if isinstance(item, dict)]


class ProfileOut(ProfileIn):
    model_config = ConfigDict(from_attributes=True)
    id: int | None = None
    updated_at: datetime | None = None


class SearchProfileIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    is_active: bool = True
    titles: list[str] = []
    keywords: list[str] = []
    locations: list[str] = []
    remote_only: bool = False
    international: bool = False
    companies: list[str] = []
    source_keys: list[str] = []
    max_queries_per_source: int = Field(default=4, ge=1, le=15)
    schedule_type: Literal["interval", "times", "manual"] = "interval"
    interval_minutes: int = Field(default=360, ge=30, le=10080)
    schedule_times: list[str] = []

    @field_validator("titles", "keywords", "locations", "companies", "source_keys")
    @classmethod
    def clean(cls, v: list[str]) -> list[str]:
        return _clean_list(v, 20)

    @field_validator("schedule_times")
    @classmethod
    def times(cls, v: list[str]) -> list[str]:
        out = []
        for t in v:
            if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", t.strip()):
                raise ValueError(f"Horário inválido: {t} (use HH:MM)")
            out.append(t.strip())
        return sorted(set(out))[:24]


class SearchProfileOut(SearchProfileIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    last_run_at: datetime | None
    next_run_at: datetime | None


class ManualSearchIn(BaseModel):
    titles: list[str] = []
    keywords: list[str] = []
    locations: list[str] = []
    companies: list[str] = []
    remote_only: bool = False
    international: bool = False
    sources: list[str] = []
    max_queries: int = Field(default=3, ge=1, le=10)

    @field_validator("titles", "keywords", "locations", "companies", "sources")
    @classmethod
    def clean(cls, v: list[str]) -> list[str]:
        return _clean_list(v, 10)


class MatchUpdate(BaseModel):
    status: AppStatus | None = None
    seen: bool | None = None


class ApplicationIn(BaseModel):
    status: AppStatus | None = None
    notes: str | None = Field(default=None, max_length=10000)
    applied_at: datetime | None = None
    contacts: list[dict[str, Any]] | None = None
    confirm_applied_by_user: bool = False  # nunca aplicamos candidaturas automaticamente


class EventIn(BaseModel):
    kind: Literal["stage", "note", "reminder"]
    title: str = Field(min_length=1, max_length=255)
    details: str | None = Field(default=None, max_length=5000)
    due_at: datetime | None = None


class EventPatch(BaseModel):
    done: bool | None = None
    title: str | None = Field(default=None, max_length=255)
    details: str | None = Field(default=None, max_length=5000)
    due_at: datetime | None = None


class SourceSettingIn(BaseModel):
    enabled: bool | None = None
    config: dict[str, Any] | None = None
    daily_quota: int | None = Field(default=None, ge=0, le=100000)


class CredentialIn(BaseModel):
    values: dict[str, Any]


class PreferencesIn(BaseModel):
    theme: Literal["light", "dark", "system"] | None = None
    match_weights: dict[str, float] | None = None
    notification_rules: dict[str, Any] | None = None
    telegram_chat_id: str | None = Field(default=None, max_length=64)
    notification_email: EmailStr | None = None
    favorite_companies: list[str] | None = None
    blocked_companies: list[str] | None = None
    weekly_report_enabled: bool | None = None

    @field_validator("match_weights")
    @classmethod
    def weights(cls, v: dict[str, float] | None) -> dict[str, float] | None:
        if v is None:
            return v
        return {k: max(0.0, min(100.0, float(val))) for k, val in v.items()}


class DeleteAccountIn(BaseModel):
    password: str = Field(max_length=128)
