"""Agregadores com API oficial que cobrem o Brasil (exigem chave gratuita).

- Adzuna: https://developer.adzuna.com/ (app_id + app_key; plano gratuito com limites).
  ATENÇÃO: o Adzuna estima salários quando a vaga não informa (salary_is_predicted=1).
  Esses valores são DESCARTADOS para não apresentar salários inventados.
- Jooble: https://jooble.org/api/about (chave gratuita mediante cadastro).
"""
from __future__ import annotations

from app.services.normalize import detect_contract, detect_work_mode, html_to_text, parse_date, parse_salary
from app.services.sources.base import JobSourceConnector, QueryPlan, QuerySpec, RawJob, SourceContext, SourceNotConfigured


def _specs(plan: QueryPlan) -> list[QuerySpec]:
    specs: list[QuerySpec] = []
    locs = [None] if plan.remote_only or not plan.locations else plan.locations
    for title in plan.titles or plan.keywords:
        for loc in locs:
            text = f"{title} remoto" if plan.remote_only else title
            specs.append(QuerySpec(text=text, location=loc, remote=plan.remote_only, country=plan.country_code))
    return specs[: plan.max_queries]


class AdzunaConnector(JobSourceConnector):
    key = "adzuna"
    name = "Adzuna"
    region = "br"
    requires_credentials = True
    credential_provider = "adzuna"
    paid = "Plano gratuito para desenvolvedores (com limite de chamadas); planos pagos para volume."
    description = "Agregador com API oficial e cobertura do Brasil (agrega diversos sites de emprego)."
    terms_note = "Exige app_id e app_key (developer.adzuna.com). Salários estimados pelo Adzuna são ignorados."
    rate_limit_per_minute = 20
    daily_quota = 200
    cache_ttl = 3 * 3600

    def check_configured(self, ctx: SourceContext) -> tuple[bool, str]:
        if ctx.credentials.get("app_id") and ctx.credentials.get("app_key"):
            return True, "ok"
        return False, "Informe app_id e app_key do Adzuna em Configurações > Integrações."

    def build_queries(self, plan: QueryPlan, ctx: SourceContext) -> list[QuerySpec]:
        return _specs(plan)

    def search(self, spec: QuerySpec, ctx: SourceContext) -> list[RawJob]:
        ok, msg = self.check_configured(ctx)
        if not ok:
            raise SourceNotConfigured(msg)
        country = (spec.country or "br").lower()
        params = {
            "app_id": ctx.credentials["app_id"], "app_key": ctx.credentials["app_key"], "what": spec.text,
            "results_per_page": 50, "max_days_old": 30, "sort_by": "date", "content-type": "application/json",
        }
        if spec.location:
            params["where"] = spec.location
        data = self.get_json(f"https://api.adzuna.com/v1/api/jobs/{country}/search/1", params=params)
        if not data:
            return []
        jobs = []
        for j in data.get("results", []):
            loc = (j.get("location") or {}).get("display_name")
            desc = html_to_text(j.get("description"))
            job = RawJob(
                source_key=self.key, source_name=self.name, external_id=str(j.get("id")), title=(j.get("title") or "").strip(),
                url=j.get("redirect_url"), company=(j.get("company") or {}).get("display_name"), description=desc,
                location=loc, posted_at=parse_date(j.get("created")), work_mode=detect_work_mode(j.get("title"), loc, desc),
                contract_type=detect_contract(" ".join(filter(None, [j.get("contract_type"), j.get("contract_time")]))),
                data_quality="partial", via="Adzuna (agregador)", raw={"category": (j.get("category") or {}).get("label")},
            )
            predicted = str(j.get("salary_is_predicted", "0")) == "1"
            if not predicted and j.get("salary_min"):
                job.salary_min = float(j["salary_min"])
                job.salary_max = float(j.get("salary_max") or 0) or None
                job.salary_currency = "BRL" if country == "br" else None
                job.salary_period = "year" if job.salary_min > 30000 else "month"
                job.salary_text = "Informado na vaga (via Adzuna)"
            jobs.append(job)
        return jobs


class JoobleConnector(JobSourceConnector):
    key = "jooble"
    name = "Jooble"
    region = "br"
    requires_credentials = True
    credential_provider = "jooble"
    paid = "Chave gratuita mediante cadastro de parceiro."
    description = "Agregador internacional com API oficial e grande cobertura de vagas no Brasil."
    terms_note = "Exige chave da API (jooble.org/api/about). A data fornecida é de atualização, não de publicação."
    rate_limit_per_minute = 20
    daily_quota = 300
    cache_ttl = 3 * 3600

    def check_configured(self, ctx: SourceContext) -> tuple[bool, str]:
        if ctx.credentials.get("api_key"):
            return True, "ok"
        return False, "Informe a chave do Jooble em Configurações > Integrações."

    def build_queries(self, plan: QueryPlan, ctx: SourceContext) -> list[QuerySpec]:
        return _specs(plan)

    def search(self, spec: QuerySpec, ctx: SourceContext) -> list[RawJob]:
        ok, msg = self.check_configured(ctx)
        if not ok:
            raise SourceNotConfigured(msg)
        body = {"keywords": spec.text, "location": spec.location or ("" if spec.remote else "Brasil"), "page": "1"}
        data = self.get_json(
            f"https://jooble.org/api/{ctx.credentials['api_key']}", method="POST", json_body=body,
            cache_key=f"jooble:{spec.text}:{spec.location}",
        )
        if not data:
            return []
        jobs = []
        for j in data.get("jobs", []):
            desc = html_to_text(j.get("snippet"))
            job = RawJob(
                source_key=self.key, source_name=self.name, external_id=str(j.get("id")), title=html_to_text(j.get("title")) or "",
                url=j.get("link"), company=j.get("company") or None, description=desc, location=j.get("location") or None,
                posted_at=None, work_mode=detect_work_mode(j.get("title"), j.get("location"), desc),
                contract_type=detect_contract(j.get("type")), data_quality="partial",
                via=(j.get("source") or "Jooble"), raw={"updated": j.get("updated")},
            )
            s = parse_salary(j.get("salary"))
            if s:
                job.salary_min, job.salary_max, job.salary_currency, job.salary_period, job.salary_text = s.min, s.max, s.currency, s.period, s.text
            jobs.append(job)
        return jobs
