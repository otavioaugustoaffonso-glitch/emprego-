"""Fontes públicas de vagas remotas (sem credenciais).

- Remotive: API pública documentada (https://remotive.com/api/remote-jobs). Exige link de volta
  e pede uso moderado (poucas chamadas por dia) -> cache longo.
- Remote OK: API pública (https://remoteok.com/api). Termos: citar "Remote OK" e linkar a vaga.
- We Work Remotely: feeds RSS públicos por categoria.
- Arbeitnow: API pública gratuita (https://www.arbeitnow.com/api/job-board-api), foco Europa.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from app.services.normalize import detect_contract, detect_work_mode, html_to_text, parse_date, parse_salary
from app.services.sources.base import JobSourceConnector, QueryPlan, QuerySpec, RawJob, SourceContext, SourceError, relevant
from app.services.queries import english_variants


def _salary_fields(job: RawJob, text: str | None) -> None:
    s = parse_salary(text)
    if s:
        job.salary_min, job.salary_max, job.salary_currency, job.salary_period, job.salary_text = s.min, s.max, s.currency, s.period, s.text


class RemotiveConnector(JobSourceConnector):
    key = "remotive"
    name = "Remotive"
    kind = "api"
    description = "Vagas 100% remotas (internacionais). API pública oficial."
    terms_note = "Gratuita. Os termos pedem crédito e link para a vaga no Remotive e poucas chamadas por dia (usamos cache de 6h)."
    rate_limit_per_minute = 4
    cache_ttl = 6 * 3600

    def build_queries(self, plan: QueryPlan, ctx: SourceContext) -> list[QuerySpec]:
        terms = []
        for t in plan.titles:
            terms.extend(english_variants(t)[:1])
        terms = list(dict.fromkeys(terms or plan.keywords))
        return [QuerySpec(text=t, remote=True) for t in terms[: plan.max_queries]]

    def search(self, spec: QuerySpec, ctx: SourceContext) -> list[RawJob]:
        data = self.get_json("https://remotive.com/api/remote-jobs", params={"search": spec.text, "limit": 50})
        if not data:
            return []
        jobs = []
        for j in data.get("jobs", []):
            desc = html_to_text(j.get("description"))
            job = RawJob(
                source_key=self.key, source_name=self.name, external_id=str(j["id"]), title=j.get("title", "").strip(),
                url=j.get("url"), company=j.get("company_name"), description=desc,
                location=j.get("candidate_required_location") or None, posted_at=parse_date(j.get("publication_date")),
                work_mode="remote", contract_type=(j.get("job_type") or None), tags=list(j.get("tags") or [])[:15],
                raw={"category": j.get("category")},
            )
            _salary_fields(job, j.get("salary"))
            if j.get("salary") and not job.salary_text:
                job.salary_text = j.get("salary")
            jobs.append(job)
        return jobs


class RemoteOKConnector(JobSourceConnector):
    key = "remoteok"
    name = "Remote OK"
    kind = "feed"
    description = "Feed público das vagas remotas mais recentes. Filtramos localmente pelo seu perfil."
    terms_note = "Gratuita. Os termos exigem citar 'Remote OK' como fonte e linkar a vaga original."
    rate_limit_per_minute = 1
    cache_ttl = 3600

    def build_queries(self, plan: QueryPlan, ctx: SourceContext) -> list[QuerySpec]:
        terms = []
        for t in plan.terms():
            terms.extend(english_variants(t))
        return [QuerySpec(text="feed", remote=True, extra={"terms": list(dict.fromkeys(terms))})]

    def search(self, spec: QuerySpec, ctx: SourceContext) -> list[RawJob]:
        data = self.get_json("https://remoteok.com/api")
        if not isinstance(data, list):
            raise SourceError("Remote OK: resposta inesperada")
        terms = spec.extra.get("terms") or []
        jobs = []
        for j in data:
            if not isinstance(j, dict) or "id" not in j or "position" not in j:
                continue
            hay = " ".join([j.get("position", ""), " ".join(j.get("tags") or [])])
            if terms and not relevant(hay, terms):
                continue
            job = RawJob(
                source_key=self.key, source_name=self.name, external_id=str(j["id"]), title=j.get("position", "").strip(),
                url=j.get("url") or j.get("apply_url"), apply_url=j.get("apply_url"), company=j.get("company") or None,
                description=html_to_text(j.get("description")), location=j.get("location") or None,
                posted_at=parse_date(j.get("date") or j.get("epoch")), work_mode="remote", tags=list(j.get("tags") or [])[:15],
            )
            try:
                smin, smax = float(j.get("salary_min") or 0), float(j.get("salary_max") or 0)
            except (TypeError, ValueError):
                smin = smax = 0
            if smin > 0:
                job.salary_min, job.salary_max, job.salary_currency, job.salary_period = smin, (smax or None), "USD", "year"
                job.salary_text = f"US$ {smin:,.0f}" + (f" - {smax:,.0f}" if smax else "") + " / ano"
            jobs.append(job)
        return jobs


class WeWorkRemotelyConnector(JobSourceConnector):
    key = "weworkremotely"
    name = "We Work Remotely"
    kind = "feed"
    description = "Feeds RSS públicos de vagas remotas por categoria."
    terms_note = "Gratuita (RSS público). Linkamos sempre a vaga original."
    rate_limit_per_minute = 30
    cache_ttl = 3600
    FEEDS = {
        "programming": "https://weworkremotely.com/categories/remote-programming-jobs.rss",
        "full-stack": "https://weworkremotely.com/categories/remote-full-stack-programming-jobs.rss",
        "back-end": "https://weworkremotely.com/categories/remote-back-end-programming-jobs.rss",
        "front-end": "https://weworkremotely.com/categories/remote-front-end-programming-jobs.rss",
        "devops": "https://weworkremotely.com/categories/remote-devops-sysadmin-jobs.rss",
        "design": "https://weworkremotely.com/categories/remote-design-jobs.rss",
        "product": "https://weworkremotely.com/categories/remote-product-jobs.rss",
        "management-finance": "https://weworkremotely.com/categories/remote-management-and-finance-jobs.rss",
        "sales-marketing": "https://weworkremotely.com/categories/remote-sales-and-marketing-jobs.rss",
        "customer-support": "https://weworkremotely.com/categories/remote-customer-support-jobs.rss",
        "all-other": "https://weworkremotely.com/categories/all-other-remote-jobs.rss",
    }

    @staticmethod
    def default_feeds(plan: QueryPlan) -> list[str]:
        """Escolhe categorias de RSS pela área dos cargos (evita baixar feeds irrelevantes)."""
        from app.services.normalize import norm

        text = norm(" ".join(plan.terms()))
        feeds = []
        if any(w in text for w in ("desenvolv", "developer", "engineer", "engenheir", "programad", "software", "dados", "data", "devops", "python", "java", "front", "back", "full")):
            feeds += ["programming", "full-stack", "back-end", "devops"]
        if any(w in text for w in ("design", "ux", "ui")):
            feeds.append("design")
        if any(w in text for w in ("produto", "product", "projeto", "project")):
            feeds.append("product")
        if any(w in text for w in ("financ", "gerente", "manager", "contab", "account")):
            feeds.append("management-finance")
        if any(w in text for w in ("vendas", "sales", "marketing")):
            feeds.append("sales-marketing")
        if any(w in text for w in ("suporte", "support", "atendimento", "customer")):
            feeds.append("customer-support")
        return feeds or ["all-other"]

    def build_queries(self, plan: QueryPlan, ctx: SourceContext) -> list[QuerySpec]:
        terms = []
        for t in plan.terms():
            terms.extend(english_variants(t))
        feeds = ctx.config.get("feeds") or self.default_feeds(plan)
        return [QuerySpec(text=f"rss:{f}", remote=True, extra={"feed": f, "terms": list(dict.fromkeys(terms))}) for f in feeds if f in self.FEEDS]

    def search(self, spec: QuerySpec, ctx: SourceContext) -> list[RawJob]:
        xml = self.get_json(self.FEEDS[spec.extra["feed"]])
        if not xml or not isinstance(xml, str):
            return []
        try:
            root = ET.fromstring(xml)
        except ET.ParseError as exc:
            raise SourceError("We Work Remotely: RSS inválido") from exc
        terms = spec.extra.get("terms") or []
        jobs = []
        for item in root.iter("item"):
            raw_title = (item.findtext("title") or "").strip()
            company, _, title = raw_title.partition(":")
            if not title:
                title, company = raw_title, ""
            title = title.strip()
            if terms and not relevant(title, terms):
                continue
            guid = (item.findtext("guid") or item.findtext("link") or "").strip()
            link = re.sub(r"\?.*$", "", (item.findtext("link") or guid).strip())
            desc = html_to_text(item.findtext("description"))
            jobs.append(RawJob(
                source_key=self.key, source_name=self.name, external_id=guid.rsplit("/", 1)[-1] or guid, title=title,
                url=link, company=company.strip() or None, description=desc, location=(item.findtext("region") or None),
                posted_at=parse_date(item.findtext("pubDate")), work_mode="remote",
                contract_type=detect_contract(item.findtext("type")), tags=[item.findtext("category") or ""],
            ))
        return jobs


class ArbeitnowConnector(JobSourceConnector):
    key = "arbeitnow"
    name = "Arbeitnow"
    kind = "feed"
    region = "europe"
    default_enabled = False
    description = "API pública gratuita com vagas na Europa (muitas remotas). Ative se buscar vagas internacionais."
    terms_note = "Gratuita para uso pessoal; os termos pedem link de volta. Uso comercial requer acordo com o Arbeitnow."
    rate_limit_per_minute = 4
    cache_ttl = 3600

    def build_queries(self, plan: QueryPlan, ctx: SourceContext) -> list[QuerySpec]:
        terms = []
        for t in plan.terms():
            terms.extend(english_variants(t))
        return [QuerySpec(text=f"page:{p}", extra={"page": p, "terms": list(dict.fromkeys(terms)), "remote_only": plan.remote_only}) for p in (1, 2)]

    def search(self, spec: QuerySpec, ctx: SourceContext) -> list[RawJob]:
        data = self.get_json("https://www.arbeitnow.com/api/job-board-api", params={"page": spec.extra["page"]})
        if not data:
            return []
        terms = spec.extra.get("terms") or []
        jobs = []
        for j in data.get("data", []):
            if terms and not relevant(j.get("title", "") + " " + " ".join(j.get("tags") or []), terms):
                continue
            if spec.extra.get("remote_only") and not j.get("remote"):
                continue
            desc = html_to_text(j.get("description"))
            jobs.append(RawJob(
                source_key=self.key, source_name=self.name, external_id=j["slug"], title=j.get("title", "").strip(),
                url=j.get("url"), company=j.get("company_name"), description=desc, location=j.get("location") or None,
                posted_at=parse_date(j.get("created_at")),
                work_mode="remote" if j.get("remote") else detect_work_mode(j.get("title"), j.get("location")),
                contract_type=detect_contract(" ".join(j.get("job_types") or [])), tags=list(j.get("tags") or []),
            ))
        return jobs
