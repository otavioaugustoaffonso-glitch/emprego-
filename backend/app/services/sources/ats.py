"""Conectores de ATS (vagas publicadas diretamente pelas empresas).

Todos usam APIs públicas e documentadas para quadros de vagas:
- Greenhouse Job Board API: https://developers.greenhouse.io/job-board.html
- Lever Postings API: https://github.com/lever/postings-api
- Ashby Job Posting API: https://developers.ashbyhq.com/docs/public-job-posting-api
- SmartRecruiters Posting API: https://developers.smartrecruiters.com/docs/posting-api

Cada empresa é identificada por um "token" (ex.: boards.greenhouse.io/<token>).
Tokens vêm de: configuração da fonte (tela Fontes), lista padrão, e descoberta
automática via resultados do Google (links para jobs.lever.co/<token>/...).
"""
from __future__ import annotations

from app.services.normalize import detect_contract, detect_work_mode, html_to_text, parse_date, parse_salary
from app.services.sources.base import JobSourceConnector, QueryPlan, QuerySpec, RawJob, SourceContext, relevant
from app.services.queries import english_variants


def _terms(plan: QueryPlan) -> list[str]:
    out: list[str] = []
    for t in plan.terms():
        out.extend(english_variants(t))
    return list(dict.fromkeys(out))


class _ATSBase(JobSourceConnector):
    kind = "ats"
    ats_name = ""
    default_tokens: tuple[str, ...] = ()
    max_companies = 25

    def tokens(self, ctx: SourceContext) -> list[str]:
        configured = [t.strip() for t in (ctx.config.get("companies") or []) if t and t.strip()]
        discovered = ctx.discovered_ats.get(self.ats_name, [])
        use_defaults = ctx.config.get("use_defaults", True)
        all_tokens = configured + list(discovered) + (list(self.default_tokens) if use_defaults else [])
        return list(dict.fromkeys(all_tokens))[: self.max_companies]

    def build_queries(self, plan: QueryPlan, ctx: SourceContext) -> list[QuerySpec]:
        terms = _terms(plan)
        return [QuerySpec(text=f"{self.ats_name}:{tok}", company=tok, extra={"terms": terms, "remote_only": plan.remote_only}) for tok in self.tokens(ctx)]

    def _keep(self, spec: QuerySpec, title: str, mode: str | None) -> bool:
        terms = spec.extra.get("terms") or []
        if terms and not relevant(title, terms):
            return False
        if spec.extra.get("remote_only") and mode not in ("remote", None):
            return False
        return True


class GreenhouseConnector(_ATSBase):
    key = "greenhouse"
    name = "Greenhouse (páginas de carreira)"
    ats_name = "greenhouse"
    description = "Vagas publicadas por empresas que usam Greenhouse. API pública oficial de quadros de vagas."
    terms_note = "Gratuita e pública. Configure os tokens das empresas (ex.: 'stone' para boards.greenhouse.io/stone)."
    default_tokens = ("quintoandar", "stone", "c6bank", "inter", "xpinc", "ebanx", "vtex", "gympass", "wildlifestudios", "gitlab")
    rate_limit_per_minute = 60
    cache_ttl = 3600

    def search(self, spec: QuerySpec, ctx: SourceContext) -> list[RawJob]:
        token = spec.company
        data = self.get_json(f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs", params={"content": "true"})
        if not data:
            return []
        jobs = []
        for j in data.get("jobs", []):
            title = (j.get("title") or "").strip()
            loc = (j.get("location") or {}).get("name")
            desc = html_to_text(j.get("content"))
            mode = detect_work_mode(title, loc, (desc or "")[:3000])
            if not self._keep(spec, title, mode):
                continue
            job = RawJob(
                source_key=self.key, source_name="Greenhouse", external_id=f"{token}:{j['id']}", title=title,
                url=j.get("absolute_url"), company=j.get("company_name") or token, description=desc, location=loc,
                posted_at=parse_date(j.get("first_published") or j.get("updated_at")), work_mode=mode,
                contract_type=detect_contract(desc[:2000] if desc else None), via=f"Site de carreiras ({token})",
                tags=[d.get("name") for d in (j.get("departments") or []) if d.get("name")],
                raw={"board": token, "updated_at": j.get("updated_at")},
            )
            s = parse_salary(desc)
            if s:
                job.salary_min, job.salary_max, job.salary_currency, job.salary_period, job.salary_text = s.min, s.max, s.currency, s.period, s.text
            jobs.append(job)
        return jobs


class LeverConnector(_ATSBase):
    key = "lever"
    name = "Lever (páginas de carreira)"
    ats_name = "lever"
    description = "Vagas publicadas por empresas que usam Lever. API pública oficial de postings."
    terms_note = "Gratuita e pública. Configure os identificadores das empresas (jobs.lever.co/<empresa>)."
    default_tokens = ("neon",)
    cache_ttl = 3600

    def search(self, spec: QuerySpec, ctx: SourceContext) -> list[RawJob]:
        token = spec.company
        data = self.get_json(f"https://api.lever.co/v0/postings/{token}", params={"mode": "json"})
        if not isinstance(data, list):
            return []
        jobs = []
        for j in data:
            title = (j.get("text") or "").strip()
            cats = j.get("categories") or {}
            loc = cats.get("location") or ", ".join(cats.get("allLocations") or []) or None
            parts = [j.get("descriptionPlain") or ""]
            for lst in j.get("lists") or []:
                parts.append(f"\n{lst.get('text', '')}:\n" + (html_to_text(lst.get("content")) or ""))
            parts.append(j.get("additionalPlain") or "")
            desc = "\n".join(p for p in parts if p).strip() or None
            wp = (j.get("workplaceType") or "").lower()
            mode = {"remote": "remote", "hybrid": "hybrid", "onsite": "onsite", "on-site": "onsite"}.get(wp) or detect_work_mode(title, loc)
            if not self._keep(spec, title, mode):
                continue
            job = RawJob(
                source_key=self.key, source_name="Lever", external_id=f"{token}:{j['id']}", title=title, url=j.get("hostedUrl"),
                apply_url=j.get("applyUrl"), company=token, description=desc, location=loc,
                posted_at=parse_date(j.get("createdAt")), work_mode=mode, contract_type=detect_contract(cats.get("commitment")),
                via=f"Site de carreiras ({token})", tags=[t for t in [cats.get("team"), cats.get("department")] if t],
                raw={"board": token, "country": j.get("country")},
            )
            sr = j.get("salaryRange") or {}
            if sr.get("min"):
                job.salary_min, job.salary_max, job.salary_currency = float(sr["min"]), float(sr.get("max") or 0) or None, sr.get("currency")
                job.salary_period = {"per-year-salary": "year", "per-month-salary": "month", "per-hour-wage": "hour"}.get(sr.get("interval"))
                job.salary_text = f"{sr.get('currency')} {sr.get('min')} - {sr.get('max')}"
            jobs.append(job)
        return jobs


class AshbyConnector(_ATSBase):
    key = "ashby"
    name = "Ashby (páginas de carreira)"
    ats_name = "ashby"
    description = "Vagas publicadas por empresas que usam Ashby. API pública oficial de job board."
    terms_note = "Gratuita e pública. Configure os nomes dos quadros (jobs.ashbyhq.com/<empresa>)."
    default_tokens = ()
    cache_ttl = 3600

    def search(self, spec: QuerySpec, ctx: SourceContext) -> list[RawJob]:
        token = spec.company
        data = self.get_json(f"https://api.ashbyhq.com/posting-api/job-board/{token}", params={"includeCompensation": "true"})
        if not data:
            return []
        jobs = []
        for j in data.get("jobs", []):
            if j.get("isListed") is False:
                continue
            title = (j.get("title") or "").strip()
            wp = (j.get("workplaceType") or "").lower()
            mode = {"remote": "remote", "hybrid": "hybrid", "onsite": "onsite"}.get(wp) or ("remote" if j.get("isRemote") else None)
            if not self._keep(spec, title, mode):
                continue
            job = RawJob(
                source_key=self.key, source_name="Ashby", external_id=f"{token}:{j['id']}", title=title, url=j.get("jobUrl"),
                apply_url=j.get("applyUrl"), company=token, description=j.get("descriptionPlain") or html_to_text(j.get("descriptionHtml")),
                location=j.get("location"), posted_at=parse_date(j.get("publishedAt")), work_mode=mode,
                contract_type=detect_contract(j.get("employmentType")), via=f"Site de carreiras ({token})",
                tags=[t for t in [j.get("department"), j.get("team")] if t], raw={"board": token},
            )
            comp = (j.get("compensation") or {}).get("compensationTierSummary")
            if comp:
                s = parse_salary(comp)
                job.salary_text = comp
                if s:
                    job.salary_min, job.salary_max, job.salary_currency, job.salary_period = s.min, s.max, s.currency, s.period or "year"
            jobs.append(job)
        return jobs


class SmartRecruitersConnector(_ATSBase):
    key = "smartrecruiters"
    name = "SmartRecruiters (páginas de carreira)"
    ats_name = "smartrecruiters"
    description = "Vagas de empresas que usam SmartRecruiters. API pública de postings (busca por empresa)."
    terms_note = "Gratuita e pública. Configure os identificadores das empresas (jobs.smartrecruiters.com/<Empresa>)."
    default_tokens = ()
    cache_ttl = 3600

    def build_queries(self, plan: QueryPlan, ctx: SourceContext) -> list[QuerySpec]:
        terms = _terms(plan)[:3] or [""]
        specs = []
        for tok in self.tokens(ctx):
            for term in terms:
                specs.append(QuerySpec(text=term, company=tok, extra={"terms": _terms(plan), "remote_only": plan.remote_only}))
        return specs

    def search(self, spec: QuerySpec, ctx: SourceContext) -> list[RawJob]:
        token = spec.company
        params = {"limit": 100, "q": spec.text}
        if spec.extra.get("country"):
            params["country"] = spec.extra["country"]
        data = self.get_json(f"https://api.smartrecruiters.com/v1/companies/{token}/postings", params=params)
        if not data:
            return []
        jobs = []
        for j in data.get("content", []):
            title = (j.get("name") or "").strip()
            loc = j.get("location") or {}
            mode = "remote" if loc.get("remote") else ("hybrid" if loc.get("hybrid") else None)
            if not self._keep(spec, title, mode):
                continue
            location = loc.get("fullLocation") or ", ".join(filter(None, [loc.get("city"), loc.get("region"), (loc.get("country") or "").upper()]))
            company = (j.get("company") or {}).get("name") or token
            jobs.append(RawJob(
                source_key=self.key, source_name="SmartRecruiters", external_id=f"{token}:{j['id']}", title=title,
                url=f"https://jobs.smartrecruiters.com/{token}/{j['id']}", company=company, description=None,
                location=location or None, posted_at=parse_date(j.get("releasedDate")), work_mode=mode,
                contract_type=detect_contract((j.get("typeOfEmployment") or {}).get("label")), via=f"Site de carreiras ({company})",
                data_quality="partial", raw={"board": token, "ref": j.get("ref"), "experienceLevel": (j.get("experienceLevel") or {}).get("label")},
            ))
        return jobs

    def fetch_details(self, job: RawJob) -> None:
        """Busca a descrição completa (endpoint de detalhe da mesma API)."""
        ref = job.raw.get("ref")
        if not ref:
            return
        data = self.get_json(ref)
        if not data:
            return
        sections = ((data.get("jobAd") or {}).get("sections") or {})
        parts = []
        for key in ("companyDescription", "jobDescription", "qualifications", "additionalInformation"):
            sec = sections.get(key) or {}
            if sec.get("text"):
                parts.append(f"{sec.get('title', '')}:\n{html_to_text(sec['text'])}")
        if parts:
            job.description = "\n\n".join(parts)
            job.data_quality = "full"
