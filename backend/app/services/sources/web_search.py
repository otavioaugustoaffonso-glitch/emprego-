"""Descoberta de vagas por mecanismos de busca (meios autorizados).

Provedores suportados (ambos exigem chave):
- Google Programmable Search Engine / Custom Search JSON API
  (https://developers.google.com/custom-search/v1/overview). 100 consultas/dia grátis;
  depois US$ 5 por 1.000 (máx. 10 mil/dia). Observação: o Google anunciou que a API
  não aceita novos clientes e será descontinuada para clientes existentes em 01/01/2027.
  Por isso o SerpAPI é o provedor recomendado.
- SerpAPI (https://serpapi.com): engines `google` (pesquisa web) e `google_jobs`
  (Google Vagas). Plano gratuito limitado; planos pagos a partir de ~US$ 75/mês.

LinkedIn, Gupy, Indeed, Catho, InfoJobs etc. NÃO são acessados diretamente: usamos apenas
resultados públicos indexados pelo Google (operador site:) e apresentamos o link original.
Nenhuma autenticação, CAPTCHA ou controle de acesso é contornado.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlsplit

from app.services.normalize import (
    detect_contract,
    detect_work_mode,
    html_to_text,
    norm,
    parse_date,
    parse_salary,
)
from app.services.sources.base import (
    JobSourceConnector,
    QueryPlan,
    QuerySpec,
    RawJob,
    SourceContext,
    SourceError,
    SourceNotConfigured,
)


# ------------------------------------------------------------------ catálogo de sites
@dataclass(frozen=True)
class SiteEntry:
    key: str
    name: str
    site_filter: str  # usado no operador site:
    job_url: str  # regex que identifica a página de UMA vaga (não listagens)
    region: str = "br"
    priority: int = 5
    default_enabled: bool = True
    note: str = ""


SITE_CATALOG: list[SiteEntry] = [
    SiteEntry("linkedin", "LinkedIn", "linkedin.com/jobs/view", r"linkedin\.com/jobs/view/", "global", 1,
              note="Somente páginas públicas indexadas pelo Google. Sem login, sem automação no LinkedIn."),
    SiteEntry("gupy", "Gupy", "gupy.io/jobs", r"\.gupy\.io/(jobs|job)/", "br", 2,
              note="Páginas públicas de vagas das empresas na Gupy (<empresa>.gupy.io/jobs/<id>)."),
    SiteEntry("indeed", "Indeed", "indeed.com", r"indeed\.com(\.br)?/.*(viewjob|rc/clk|jk=|/cmp/[^/]+/jobs/)", "global", 3),
    SiteEntry("infojobs", "InfoJobs", "infojobs.com.br", r"infojobs\.com\.br/vaga-de-", "br", 4),
    SiteEntry("catho", "Catho", "catho.com.br/vagas", r"catho\.com\.br/vagas/[^/]+/\d+", "br", 4),
    SiteEntry("vagas_com", "Vagas.com.br", "vagas.com.br/vagas", r"vagas\.com\.br/vagas/v\d+", "br", 4),
    SiteEntry("trabalha_brasil", "Trabalha Brasil", "trabalhabrasil.com.br", r"trabalhabrasil\.com\.br/vaga-", "br", 5),
    SiteEntry("empregos_com", "Empregos.com.br", "empregos.com.br", r"empregos\.com\.br/.*vaga", "br", 5),
    SiteEntry("bne", "BNE", "bne.com.br", r"bne\.com\.br/vaga-de-emprego", "br", 5),
    SiteEntry("programathor", "Programathor", "programathor.com.br/jobs", r"programathor\.com\.br/jobs/\d+", "br", 5),
    SiteEntry("geekhunter", "GeekHunter", "geekhunter.com.br/vagas", r"geekhunter\.com\.br/vagas/.+", "br", 5),
    SiteEntry("99jobs", "99jobs", "99jobs.com", r"99jobs\.com/.+/jobs/\d+", "br", 6),
    SiteEntry("abler", "Abler", "abler.com.br", r"abler\.com\.br/.*vaga", "br", 6),
    SiteEntry("pandape", "Pandapé", "pandape.infojobs.com.br", r"pandape\.infojobs\.com\.br/.+", "br", 6),
    SiteEntry("revelo", "Revelo", "revelo.com.br", r"revelo\.com(\.br)?/.*(vaga|job)", "br", 7, default_enabled=False),
    SiteEntry("glassdoor", "Glassdoor", "glassdoor.com.br", r"glassdoor\.[a-z.]+/(job-listing|Vaga|vaga|Emprego/.*jl=)", "global", 6),
    SiteEntry("wellfound", "Wellfound", "wellfound.com", r"wellfound\.com/(jobs/\d+|company/[^/]+/jobs/\d+)", "intl", 7, default_enabled=False),
    SiteEntry("monster", "Monster", "monster.com", r"monster\.[a-z.]+/(job-openings|job/)", "intl", 8, default_enabled=False),
    SiteEntry("ziprecruiter", "ZipRecruiter", "ziprecruiter.com", r"ziprecruiter\.com/(c/[^/]+/[Jj]ob/|jobs/)", "intl", 8, default_enabled=False),
    SiteEntry("careers", "Sites de carreira (ATS)", "jobs.lever.co OR site:boards.greenhouse.io OR site:job-boards.greenhouse.io OR site:jobs.ashbyhq.com OR site:apply.workable.com OR site:jobs.smartrecruiters.com",
              r"(jobs\.lever\.co/[^/]+/[0-9a-f-]{20,}|(boards|job-boards)\.greenhouse\.io/[^/]+/jobs/\d+|jobs\.ashbyhq\.com/[^/]+/[0-9a-f-]{20,}|apply\.workable\.com/[^/]+/j/|jobs\.smartrecruiters\.com/[^/]+/\d+|\.recruitee\.com/o/)",
              "global", 3, note="Vagas publicadas diretamente nas páginas de carreira das empresas."),
]
SITE_BY_KEY = {s.key: s for s in SITE_CATALOG}

CLOSED_PATTERNS = re.compile(
    r"(n[aã]o (est[aá]|aceita) (mais )?(recebendo|aceitando)? ?candidaturas|vaga (encerrada|expirada|fechada)|"
    r"no longer accepting applications|this job (is no longer|has expired)|position (has been )?filled)",
    re.I,
)


def classify_url(url: str, allowed: list[SiteEntry] | None = None) -> SiteEntry | None:
    for site in allowed or SITE_CATALOG:
        if re.search(site.job_url, url, re.I):
            return site
    return None


# ------------------------------------------------------------------ provedores
@dataclass
class SearchHit:
    title: str
    url: str
    snippet: str = ""
    date_text: str | None = None
    structured: dict[str, Any] = field(default_factory=dict)


def parse_relative_date(text: str | None, now: datetime | None = None) -> datetime | None:
    """Converte "3 days ago" / "há 3 dias" / "Nov 20, 2026" em data. None se não reconhecer."""
    if not text:
        return None
    now = now or datetime.now(timezone.utc)
    t = norm(text)
    m = re.search(r"(\d+)\+?\s*(minute|minuto|hour|hora|day|dia|week|semana|month|mes|mese)s?\s*(ago|atras)?", t)
    if m and ("ago" in t or "ha " in t or "atras" in t or t.startswith(m.group(0))):
        n = int(m.group(1))
        unit = m.group(2)
        delta = {"minute": timedelta(minutes=n), "minuto": timedelta(minutes=n), "hour": timedelta(hours=n), "hora": timedelta(hours=n),
                 "day": timedelta(days=n), "dia": timedelta(days=n), "week": timedelta(weeks=n), "semana": timedelta(weeks=n),
                 "month": timedelta(days=30 * n), "mes": timedelta(days=30 * n), "mese": timedelta(days=30 * n)}[unit]
        return now - delta
    if re.search(r"\b(today|hoje|just posted|agora)\b", t):
        return now
    if re.search(r"\b(yesterday|ontem)\b", t):
        return now - timedelta(days=1)
    for fmt in ("%b %d, %Y", "%d %b %Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text.strip(), fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


class GoogleCSEProvider(JobSourceConnector):
    """Usado internamente pelos conectores de sites. Também aparece como fonte para status/cota."""

    key = "google_cse"
    name = "Google Programmable Search"
    kind = "search_engine"
    requires_credentials = True
    credential_provider = "google_cse"
    paid = "100 consultas/dia grátis; US$ 5 por 1.000 adicionais. API em descontinuação (01/01/2027)."
    description = "Pesquisa Google via Custom Search JSON API. Usado para descobrir vagas no LinkedIn, Gupy, Indeed e outros sites."
    terms_note = "Exige API key (Google Cloud) e o ID do mecanismo (cx) configurado para pesquisar a web inteira."
    rate_limit_per_minute = 60
    daily_quota = 100
    cache_ttl = 6 * 3600

    def check_configured(self, ctx: SourceContext) -> tuple[bool, str]:
        c = ctx.credentials
        if c.get("api_key") and c.get("cx"):
            return True, "ok"
        return False, "Informe API key e CX do Google Programmable Search em Configurações > Integrações."

    def build_queries(self, plan: QueryPlan, ctx: SourceContext) -> list[QuerySpec]:
        return []  # executado via conectores de sites

    def search(self, spec: QuerySpec, ctx: SourceContext) -> list[RawJob]:
        return []

    def web_search(self, query: str, ctx: SourceContext, country: str = "br", num: int = 10) -> list[SearchHit]:
        ok, msg = self.check_configured(ctx)
        if not ok:
            raise SourceNotConfigured(msg)
        params = {"key": ctx.credentials["api_key"], "cx": ctx.credentials["cx"], "q": query, "num": min(num, 10),
                  "dateRestrict": "m1", "gl": country, "hl": "pt-BR" if country == "br" else "en"}
        data = self.get_json("https://www.googleapis.com/customsearch/v1", params=params, cache_key=f"cse:{query}:{country}")
        if data is None:
            raise SourceError("Google CSE: endpoint não encontrado (verifique o CX)")
        if isinstance(data, dict) and data.get("error"):
            raise SourceError(f"Google CSE: {data['error'].get('message')}")
        hits = []
        for item in data.get("items", []) or []:
            pagemap = item.get("pagemap") or {}
            structured = {}
            jp = (pagemap.get("jobposting") or [{}])[0]
            if jp:
                structured = jp
            meta = (pagemap.get("metatags") or [{}])[0]
            hits.append(SearchHit(
                title=item.get("title", ""), url=item.get("link", ""), snippet=item.get("snippet", ""),
                date_text=jp.get("dateposted") or meta.get("article:published_time"), structured={**structured, "og_title": meta.get("og:title"), "og_description": meta.get("og:description")},
            ))
        return hits


class SerpApiProvider(JobSourceConnector):
    key = "serpapi"
    name = "SerpAPI (Google)"
    kind = "search_engine"
    requires_credentials = True
    credential_provider = "serpapi"
    paid = "Plano gratuito com cota mensal pequena; planos pagos a partir de ~US$ 75/mês."
    description = "Pesquisa Google via SerpAPI. Provedor recomendado para descoberta de vagas em LinkedIn, Gupy, Indeed etc."
    terms_note = "Exige API key da SerpAPI. Cada consulta consome 1 crédito."
    rate_limit_per_minute = 30
    daily_quota = 50
    cache_ttl = 6 * 3600

    def check_configured(self, ctx: SourceContext) -> tuple[bool, str]:
        if ctx.credentials.get("api_key"):
            return True, "ok"
        return False, "Informe a API key da SerpAPI em Configurações > Integrações."

    def build_queries(self, plan: QueryPlan, ctx: SourceContext) -> list[QuerySpec]:
        return []

    def search(self, spec: QuerySpec, ctx: SourceContext) -> list[RawJob]:
        return []

    def web_search(self, query: str, ctx: SourceContext, country: str = "br", num: int = 10) -> list[SearchHit]:
        ok, msg = self.check_configured(ctx)
        if not ok:
            raise SourceNotConfigured(msg)
        params = {"engine": "google", "q": query, "api_key": ctx.credentials["api_key"], "num": num, "gl": country,
                  "hl": "pt-br" if country == "br" else "en", "tbs": "qdr:m"}
        data = self.get_json("https://serpapi.com/search.json", params=params, cache_key=f"serp:{query}:{country}")
        if not data:
            return []
        if data.get("error"):
            if "hasn't returned any results" in data["error"]:
                return []
            raise SourceError(f"SerpAPI: {data['error']}")
        return [SearchHit(title=r.get("title", ""), url=r.get("link", ""), snippet=r.get("snippet", ""), date_text=r.get("date"))
                for r in data.get("organic_results", []) or []]


PROVIDERS = {"serpapi": SerpApiProvider(), "google_cse": GoogleCSEProvider()}


def pick_provider(ctx: SourceContext) -> tuple[JobSourceConnector, SourceContext]:
    """Escolhe o provedor de busca configurado (preferência do usuário, depois SerpAPI, depois Google CSE)."""
    creds_by_provider: dict[str, dict] = ctx.credentials.get("_providers", {})
    order = [ctx.config.get("provider")] if ctx.config.get("provider") else []
    order += ["serpapi", "google_cse"]
    for key in order:
        if key in PROVIDERS:
            pctx = SourceContext(user_id=ctx.user_id, credentials=creds_by_provider.get(key, {}))
            ok, _ = PROVIDERS[key].check_configured(pctx)
            if ok:
                return PROVIDERS[key], pctx
    raise SourceNotConfigured("Nenhum provedor de pesquisa Google configurado (SerpAPI ou Google Programmable Search).")


# ------------------------------------------------------------------ parsing de resultados
LINKEDIN_HIRING = re.compile(r"^(?P<company>.+?)\s+(contratando|hiring|está contratando|esta contratando)\s+(?P<title>.+?)(\s+(em|in)\s+(?P<loc>.+))?$", re.I)


def parse_hit(hit: SearchHit, site: SiteEntry) -> RawJob | None:
    url = hit.url
    title_raw = re.sub(r"\s*[|–-]\s*(LinkedIn|Indeed.*|Glassdoor.*|Catho|InfoJobs|Vagas\.com.*|Gupy|Trabalha Brasil.*|BNE|99jobs.*|Programathor|GeekHunter|Lever|Greenhouse|Ashby)\s*$", "", hit.title or "", flags=re.I).strip()
    title, company, location = title_raw, None, None
    m = LINKEDIN_HIRING.match(title_raw)
    if m:
        title, company, location = m.group("title"), m.group("company"), m.group("loc")
    else:
        parts = [p.strip() for p in re.split(r"\s+[|–-]\s+", title_raw) if p.strip()]
        if len(parts) >= 2:
            title = parts[0]
            rest = parts[1:]
            # heurística: elemento com UF/cidade = local; o outro = empresa
            for p in rest:
                if re.search(r"\b([A-Z]{2})\b$|remot|home office|hybrid|híbrido|brasil|brazil", p, re.I) and location is None:
                    location = p
                elif company is None:
                    company = p
    title = re.sub(r"^(vaga( de)?|job|emprego)[:\s]+", "", title, flags=re.I).strip(" -|:")
    if not title or len(title) < 3:
        return None

    # empresa pelo subdomínio/caminho quando confiável
    host = urlsplit(url).netloc.lower()
    path = urlsplit(url).path
    if host.endswith(".gupy.io") and not company:
        company = host.split(".")[0].replace("-", " ").title()
    ats = None
    mm = re.search(r"jobs\.lever\.co/([^/]+)/", url) or re.search(r"(?:boards|job-boards)\.greenhouse\.io/([^/]+)/jobs", url) or re.search(r"jobs\.ashbyhq\.com/([^/]+)/", url)
    if mm:
        token = mm.group(1)
        ats = ("lever" if "lever" in url else "greenhouse" if "greenhouse" in url else "ashby", token)
        company = company or token.replace("-", " ").title()

    s = hit.structured or {}
    snippet = html_to_text(hit.snippet) or ""
    description = "\n".join(filter(None, [s.get("description") and html_to_text(s.get("description")), s.get("og_description"), snippet])) or None
    if s.get("hiringorganization") and not company:
        company = s.get("hiringorganization")
    posted = parse_date(s.get("dateposted")) or parse_relative_date(hit.date_text) or _date_in_snippet(snippet)
    status = "expired" if CLOSED_PATTERNS.search(f"{hit.title} {snippet}") else "active"
    job = RawJob(
        source_key=f"site_{site.key}", source_name=f"{site.name} (via Google)", external_id=url, title=title, url=url,
        company=company, description=description, location=location or s.get("joblocation"), posted_at=posted,
        work_mode=detect_work_mode(title, location, snippet), contract_type=detect_contract(snippet), via=site.name,
        status=status, data_quality="partial", raw={"search_title": hit.title, "snippet": snippet, "date_text": hit.date_text, "ats": ats, "path": path},
    )
    sal = parse_salary(snippet)
    if sal:
        job.salary_min, job.salary_max, job.salary_currency, job.salary_period, job.salary_text = sal.min, sal.max, sal.currency, sal.period, sal.text
    return job


def _date_in_snippet(snippet: str) -> datetime | None:
    m = re.match(r"^\s*([^·—]{3,30}?)\s*[·—-]\s", snippet or "")
    return parse_relative_date(m.group(1)) if m else None


class SiteSearchConnector(JobSourceConnector):
    """Descobre vagas de um site via pesquisa Google (site:)."""

    kind = "search_site"
    requires_credentials = True
    credential_provider = "web_search"
    paid = "Usa a cota do SerpAPI ou do Google Programmable Search."
    rate_limit_per_minute = 30
    cache_ttl = 6 * 3600

    def __init__(self, site: SiteEntry):
        self.site = site
        self.key = f"site_{site.key}"
        self.name = site.name
        self.region = site.region
        self.default_enabled = site.default_enabled
        self.description = f"Vagas públicas de {site.name} encontradas pelo Google (site:{site.site_filter.split(' ')[0]})."
        self.terms_note = site.note or f"Não acessamos {site.name} diretamente; apresentamos o link original indexado."

    def check_configured(self, ctx: SourceContext) -> tuple[bool, str]:
        try:
            pick_provider(ctx)
            return True, "ok"
        except SourceNotConfigured as exc:
            return False, str(exc)

    def build_queries(self, plan: QueryPlan, ctx: SourceContext) -> list[QuerySpec]:
        from app.services.queries import keyword_combinations

        specs = []
        for combo in keyword_combinations(plan)[: plan.max_queries]:
            specs.append(QuerySpec(text=f"site:{self.site.site_filter} {combo}", extra={"sites": [self.site.key]}))
        return specs

    def search(self, spec: QuerySpec, ctx: SourceContext) -> list[RawJob]:
        provider, pctx = pick_provider(ctx)
        hits = provider.web_search(spec.text, pctx, country=spec.country or "br")
        allowed = [SITE_BY_KEY[k] for k in spec.extra.get("sites", [self.site.key])]
        jobs = []
        for hit in hits:
            site = classify_url(hit.url, allowed)
            if not site:
                continue  # não é página de uma vaga específica (ex.: listagem) -> descartado
            job = parse_hit(hit, site)
            if job:
                job.raw["provider"] = provider.key
                jobs.append(job)
        return jobs


def group_site_specs(site_connectors: list[SiteSearchConnector], plan: QueryPlan, batch: int = 4) -> list[QuerySpec]:
    """Agrupa sites em consultas com OR para economizar cota. LinkedIn sempre sozinho (prioritário)."""
    from app.services.queries import keyword_combinations

    combos = keyword_combinations(plan)[: plan.max_queries]
    ordered = sorted(site_connectors, key=lambda c: c.site.priority)
    groups: list[list[SiteSearchConnector]] = []
    current: list[SiteSearchConnector] = []
    for c in ordered:
        if c.site.key in ("linkedin", "careers", "gupy"):
            groups.append([c])
            continue
        current.append(c)
        if len(current) >= batch:
            groups.append(current)
            current = []
    if current:
        groups.append(current)
    specs = []
    for group in groups:
        site_expr = " OR ".join(f"site:{c.site.site_filter}" for c in group)
        if len(group) > 1 or " OR " in site_expr:
            site_expr = f"({site_expr})"
        for combo in combos:
            specs.append(QuerySpec(text=f"{site_expr} {combo}", country=plan.country_code if not plan.international else None,
                                   extra={"sites": [c.site.key for c in group]}))
    return specs


class GoogleJobsConnector(JobSourceConnector):
    """Google Vagas (Google for Jobs) via SerpAPI engine=google_jobs."""

    key = "google_jobs"
    name = "Google Vagas (via SerpAPI)"
    kind = "api"
    requires_credentials = True
    credential_provider = "serpapi"
    paid = "Usa créditos da SerpAPI (1 por consulta)."
    description = "Resultados estruturados do Google Vagas: agrega LinkedIn, Gupy, Indeed, Catho, InfoJobs e sites de empresas."
    terms_note = "Provedor autorizado (SerpAPI). Os links de candidatura apontam para as plataformas originais."
    rate_limit_per_minute = 30
    daily_quota = 50
    cache_ttl = 6 * 3600

    def check_configured(self, ctx: SourceContext) -> tuple[bool, str]:
        return (True, "ok") if ctx.credentials.get("api_key") else (False, "Informe a API key da SerpAPI em Configurações > Integrações.")

    def build_queries(self, plan: QueryPlan, ctx: SourceContext) -> list[QuerySpec]:
        specs = []
        locs = plan.locations or [None]
        for title in plan.titles or plan.keywords:
            for loc in locs:
                text = f"{title} remoto" if plan.remote_only else title
                specs.append(QuerySpec(text=text, location=None if plan.remote_only else loc, remote=plan.remote_only, country=plan.country_code))
        return specs[: plan.max_queries]

    def search(self, spec: QuerySpec, ctx: SourceContext) -> list[RawJob]:
        ok, msg = self.check_configured(ctx)
        if not ok:
            raise SourceNotConfigured(msg)
        q = spec.text + (f" {spec.location}" if spec.location else "")
        params = {"engine": "google_jobs", "q": q, "api_key": ctx.credentials["api_key"], "hl": "pt-br" if (spec.country or "br") == "br" else "en",
                  "gl": spec.country or "br"}
        if spec.remote:
            params["ltype"] = "1"
        data = self.get_json("https://serpapi.com/search.json", params=params, cache_key=f"gjobs:{q}:{spec.remote}")
        if not data:
            return []
        if data.get("error"):
            if "hasn't returned any results" in data["error"]:
                return []
            raise SourceError(f"Google Vagas/SerpAPI: {data['error']}")
        now = datetime.now(timezone.utc)
        jobs = []
        for j in data.get("jobs_results", []) or []:
            ext = j.get("detected_extensions") or {}
            highlights = []
            for h in j.get("job_highlights") or []:
                highlights.append(f"{h.get('title', '')}:\n" + "\n".join(f"• {i}" for i in h.get("items", [])))
            desc = "\n\n".join(filter(None, [j.get("description"), *highlights])) or None
            options = j.get("apply_options") or []
            url = options[0]["link"] if options else j.get("share_link")
            if not url:
                continue
            mode = "remote" if ext.get("work_from_home") else detect_work_mode(j.get("title"), j.get("location"), (desc or "")[:2000])
            posted = parse_relative_date(ext.get("posted_at"), now)
            job = RawJob(
                source_key=self.key, source_name=self.name, external_id=j.get("job_id") or url, title=(j.get("title") or "").strip(),
                url=url, company=j.get("company_name"), description=desc, location=j.get("location"), posted_at=posted,
                work_mode=mode, contract_type=detect_contract(ext.get("schedule_type")),
                via=(j.get("via") or "").replace("via ", "").replace("por ", "") or None,
                raw={"apply_options": options, "posted_at_text": ext.get("posted_at"), "posted_at_precision": "aproximada" if posted else None,
                     "share_link": j.get("share_link")},
            )
            sal = parse_salary(ext.get("salary") or "")
            if sal:
                job.salary_min, job.salary_max, job.salary_currency, job.salary_period, job.salary_text = sal.min, sal.max, sal.currency, sal.period, sal.text
            jobs.append(job)
        return jobs
