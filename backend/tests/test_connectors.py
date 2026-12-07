"""Conectores: parsers testados com respostas no formato real de cada API (HTTP simulado com respx).

Os testes "live" (rede real, fontes gratuitas) ficam em test_live_sources.py e só rodam com RUN_LIVE=1.
"""
import httpx
import respx

from app.services.sources.aggregators import AdzunaConnector, JoobleConnector
from app.services.sources.ats import GreenhouseConnector, LeverConnector
from app.services.sources.base import QueryPlan, QuerySpec, SourceContext, SourceNotConfigured
from app.services.sources.remote_boards import RemotiveConnector, WeWorkRemotelyConnector
from app.services.sources.web_search import GoogleJobsConnector, SiteSearchConnector, SITE_BY_KEY, group_site_specs

PLAN = QueryPlan(titles=["Analista de Dados"], keywords=["SQL"], locations=["São Paulo, SP"], max_queries=2)


@respx.mock
def test_remotive_parser():
    respx.get("https://remotive.com/api/remote-jobs").mock(return_value=httpx.Response(200, json={"jobs": [{
        "id": 1, "url": "https://remotive.com/remote-jobs/data/x-1", "title": "Data Analyst", "company_name": "ACME", "tags": ["sql"],
        "job_type": "full_time", "publication_date": "2026-12-01T10:00:00", "candidate_required_location": "LATAM", "salary": "",
        "description": "<p>Requirements:</p><ul><li>3+ years of SQL</li></ul>"}]}))
    jobs = RemotiveConnector().search(QuerySpec(text="data analyst"), SourceContext(user_id=1))
    j = jobs[0]
    assert j.title == "Data Analyst" and j.company == "ACME" and j.work_mode == "remote" and j.posted_at.day == 1
    assert j.salary_min is None  # vazio na fonte -> não inventado
    assert "SQL" in j.description


@respx.mock
def test_wwr_rss_parser_filters_by_terms():
    rss = """<?xml version="1.0"?><rss><channel>
    <item><title>ACME: Senior Data Analyst</title><region>Anywhere in the World</region><category>Programming</category>
    <description>&lt;p&gt;SQL and Python&lt;/p&gt;</description><pubDate>Wed, 18 Nov 2026 11:30:53 +0000</pubDate>
    <guid>https://weworkremotely.com/remote-jobs/acme-senior-data-analyst</guid>
    <link>https://weworkremotely.com/remote-jobs/acme-senior-data-analyst?utm_source=rss</link></item>
    <item><title>Other: Graphic Designer</title><guid>https://weworkremotely.com/remote-jobs/other-designer</guid></item>
    </channel></rss>"""
    respx.get(url__startswith="https://weworkremotely.com/").mock(return_value=httpx.Response(200, text=rss, headers={"content-type": "application/rss+xml"}))
    conn = WeWorkRemotelyConnector()
    spec = conn.build_queries(PLAN, SourceContext(user_id=1))[0]
    jobs = conn.search(spec, SourceContext(user_id=1))
    assert [j.title for j in jobs] == ["Senior Data Analyst"]
    assert jobs[0].url == "https://weworkremotely.com/remote-jobs/acme-senior-data-analyst"


@respx.mock
def test_greenhouse_and_lever():
    respx.get("https://boards-api.greenhouse.io/v1/boards/acme/jobs").mock(return_value=httpx.Response(200, json={"jobs": [
        {"id": 11, "title": "Analista de Dados Pleno", "absolute_url": "https://job-boards.greenhouse.io/acme/jobs/11", "company_name": "ACME",
         "location": {"name": "São Paulo, SP - Híbrido"}, "first_published": "2026-11-30T10:00:00-03:00",
         "content": "&lt;p&gt;Requisitos: SQL&lt;/p&gt;", "departments": [{"name": "Dados"}]},
        {"id": 12, "title": "Vendedor", "absolute_url": "https://job-boards.greenhouse.io/acme/jobs/12", "location": {"name": "RJ"}, "content": ""}]}))
    ctx = SourceContext(user_id=1, config={"companies": ["acme"], "use_defaults": False})
    conn = GreenhouseConnector()
    specs = conn.build_queries(PLAN, ctx)
    assert [s.company for s in specs] == ["acme"]
    jobs = conn.search(specs[0], ctx)
    assert len(jobs) == 1 and jobs[0].work_mode == "hybrid" and jobs[0].external_id == "acme:11"
    respx.get("https://api.lever.co/v0/postings/beta").mock(return_value=httpx.Response(200, json=[
        {"id": "abc", "text": "Data Analyst", "hostedUrl": "https://jobs.lever.co/beta/abc", "applyUrl": "https://jobs.lever.co/beta/abc/apply",
         "categories": {"location": "Remote - Brazil", "commitment": "Full-time"}, "workplaceType": "remote", "createdAt": 1796072328947,
         "descriptionPlain": "We need SQL", "lists": [{"text": "Requirements", "content": "<li>SQL</li>"}],
         "salaryRange": {"min": 8000, "max": 12000, "currency": "BRL", "interval": "per-month-salary"}}]))
    lctx = SourceContext(user_id=1, config={"companies": ["beta"], "use_defaults": False})
    lj = LeverConnector().search(LeverConnector().build_queries(PLAN, lctx)[0], lctx)[0]
    assert lj.work_mode == "remote" and lj.salary_min == 8000 and lj.salary_period == "month" and "Requirements" in lj.description


@respx.mock
def test_adzuna_ignores_predicted_salary_and_requires_keys():
    conn = AdzunaConnector()
    try:
        conn.search(QuerySpec(text="analista"), SourceContext(user_id=1))
        raise AssertionError("deveria exigir credenciais")
    except SourceNotConfigured:
        pass
    respx.get("https://api.adzuna.com/v1/api/jobs/br/search/1").mock(return_value=httpx.Response(200, json={"results": [
        {"id": "1", "title": "Analista de Dados", "description": "SQL", "redirect_url": "https://www.adzuna.com.br/land/ad/1",
         "company": {"display_name": "X"}, "location": {"display_name": "São Paulo"}, "created": "2026-12-01T00:00:00Z",
         "salary_min": 9000, "salary_max": 9000, "salary_is_predicted": "1"},
        {"id": "2", "title": "Analista BI", "description": "Power BI", "redirect_url": "https://www.adzuna.com.br/land/ad/2",
         "company": {"display_name": "Y"}, "location": {"display_name": "Campinas"}, "created": "2026-12-02T00:00:00Z",
         "salary_min": 6000, "salary_max": 8000, "salary_is_predicted": "0"}]}))
    jobs = conn.search(QuerySpec(text="analista", country="br"), SourceContext(user_id=1, credentials={"app_id": "a", "app_key": "b"}))
    assert jobs[0].salary_min is None  # estimado pelo Adzuna: descartado
    assert jobs[1].salary_min == 6000 and jobs[1].salary_max == 8000


@respx.mock
def test_jooble():
    respx.post("https://jooble.org/api/KEY").mock(return_value=httpx.Response(200, json={"totalCount": 1, "jobs": [
        {"id": 5, "title": "Analista de Dados", "location": "São Paulo, SP", "snippet": "SQL e Python. Remoto.", "salary": "R$ 7.000",
         "source": "catho.com.br", "type": "CLT", "link": "https://jooble.org/desc/5", "company": "Z", "updated": "2026-12-01T00:00:00"}]}))
    j = JoobleConnector().search(QuerySpec(text="analista"), SourceContext(user_id=1, credentials={"api_key": "KEY"}))[0]
    assert j.posted_at is None  # "updated" não é data de publicação
    assert j.salary_min == 7000 and j.contract_type == "clt" and j.via == "catho.com.br"


@respx.mock
def test_google_site_search_via_serpapi_linkedin_gupy():
    route = respx.get("https://serpapi.com/search.json").mock(return_value=httpx.Response(200, json={"organic_results": [
        {"title": "Empresa Alfa contratando Analista de Dados em São Paulo, SP | LinkedIn",
         "link": "https://br.linkedin.com/jobs/view/analista-de-dados-at-empresa-alfa-4012345678", "snippet": "Requisitos: SQL", "date": "2 days ago"},
        {"title": "Vagas de Analista de Dados | LinkedIn", "link": "https://br.linkedin.com/jobs/analista-de-dados-vagas", "snippet": "1.000 vagas"},
        {"title": "Analista de Dados Pleno - Remoto", "link": "https://empresabeta.gupy.io/jobs/123456?jobBoardSource=gupy_public_page",
         "snippet": "Modelo remoto"}]}))
    ctx = SourceContext(user_id=1, credentials={"_providers": {"serpapi": {"api_key": "K"}, "google_cse": {}}})
    conns = [SiteSearchConnector(SITE_BY_KEY["linkedin"]), SiteSearchConnector(SITE_BY_KEY["gupy"]), SiteSearchConnector(SITE_BY_KEY["catho"]),
             SiteSearchConnector(SITE_BY_KEY["infojobs"])]
    specs = group_site_specs(conns, PLAN)
    assert any("site:linkedin.com/jobs/view" in s.text for s in specs)
    assert any("site:catho.com.br/vagas OR site:infojobs.com.br" in s.text for s in specs)  # agrupados para economizar cota
    spec = QuerySpec(text=specs[0].text, extra={"sites": ["linkedin", "gupy"]})
    jobs = conns[0].search(spec, ctx)
    assert len(jobs) == 2  # a página de listagem foi descartada
    li = next(j for j in jobs if j.source_key == "site_linkedin")
    assert li.company == "Empresa Alfa" and li.title == "Analista de Dados" and li.posted_at is not None
    gp = next(j for j in jobs if j.source_key == "site_gupy")
    assert gp.company == "Empresabeta" and gp.work_mode == "remote"
    assert route.calls[0].request.url.params["engine"] == "google"


@respx.mock
def test_google_jobs_parser():
    respx.get("https://serpapi.com/search.json").mock(return_value=httpx.Response(200, json={"jobs_results": [{
        "title": "Analista de Dados", "company_name": "Gama", "location": "São Paulo, SP", "via": "LinkedIn", "description": "Vaga de dados",
        "job_highlights": [{"title": "Qualifications", "items": ["SQL", "Python"]}], "job_id": "eyJ",
        "detected_extensions": {"posted_at": "3 days ago", "schedule_type": "Full-time", "work_from_home": True, "salary": "R$ 8 mil–R$ 10 mil por mês"},
        "apply_options": [{"title": "LinkedIn", "link": "https://br.linkedin.com/jobs/view/4011111111"}]}]}))
    j = GoogleJobsConnector().search(QuerySpec(text="Analista de Dados", country="br"), SourceContext(user_id=1, credentials={"api_key": "K"}))[0]
    assert j.url.startswith("https://br.linkedin.com/jobs/view/") and j.via == "LinkedIn"
    assert j.work_mode == "remote" and j.posted_at is not None and j.raw["posted_at_precision"] == "aproximada"
    assert "Qualifications" in j.description
    assert j.salary_min == 8000 and j.salary_max == 10000


def test_site_connector_reports_missing_provider():
    ok, msg = SiteSearchConnector(SITE_BY_KEY["linkedin"]).check_configured(SourceContext(user_id=1, credentials={"_providers": {}}))
    assert not ok and "SerpAPI" in msg
