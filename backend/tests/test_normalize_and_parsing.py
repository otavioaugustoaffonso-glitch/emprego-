from app.services.job_parser import detect_education, detect_years_required, extract_job_requirements, split_requirements
from app.services.normalize import (
    canonical_url,
    detect_seniority,
    detect_work_mode,
    job_fingerprint,
    parse_date,
    parse_location,
    parse_salary,
)
from app.services.sources.web_search import SITE_BY_KEY, SearchHit, classify_url, parse_hit, parse_relative_date

DESCRIPTION = """Sobre a vaga
Buscamos Analista de Dados para o time de BI.

Requisitos:
- Experiência de 3 anos com SQL e Python
- Ensino superior completo em Estatística, Computação ou áreas afins
- Conhecimento em Power BI
- Inglês avançado

Diferenciais:
- Conhecimento em Airflow
- Experiência com AWS

Benefícios:
- Vale refeição
"""


def test_salary_parsing():
    s = parse_salary("Salário: R$ 5.000,00 - R$ 7.500,00 por mês")
    assert (s.min, s.max, s.currency, s.period) == (5000, 7500, "BRL", "month")
    s = parse_salary("$110k - $170k per year")
    assert (s.min, s.max, s.currency, s.period) == (110000, 170000, "USD", "year")
    assert parse_salary("Salário a combinar") is None
    assert parse_salary(None) is None


def test_canonical_url_and_fingerprint():
    a = canonical_url("https://br.linkedin.com/jobs/view/analista-de-dados-at-empresa-3912345678?trk=public&refId=x")
    b = canonical_url("https://www.linkedin.com/jobs/view/3912345678/")
    assert a == b == "https://linkedin.com/jobs/view/3912345678"
    assert canonical_url("https://x.gupy.io/jobs/123?utm_source=google&jobBoardSource=gupy_public_page") == \
        canonical_url("https://x.gupy.io/jobs/123?jobBoardSource=gupy_public_page")
    f1 = job_fingerprint("Analista de Dados Pleno (Remoto)", "Empresa X Ltda", "São Paulo")
    f2 = job_fingerprint("analista de dados pleno", "EMPRESA X", "Sao Paulo")
    assert f1 == f2


def test_detectors():
    assert detect_work_mode("Analista - Remoto") == "remote"
    assert detect_work_mode("Modelo híbrido em SP") == "hybrid"
    assert detect_work_mode("Sem informação") is None
    assert detect_seniority("Desenvolvedor Python Sr") == "senior"
    assert detect_seniority("Estágio em Dados") == "estagio"
    loc = parse_location("São Paulo, SP, Brasil")
    assert (loc.city, loc.state, loc.country) == ("São Paulo", "SP", "Brasil")
    assert parse_date("2026-11-20T10:00:00Z").year == 2026
    assert parse_date("Wed, 18 Nov 2026 11:30:53 +0000").day == 18


def test_requirements_split_required_vs_desirable():
    sections = split_requirements(DESCRIPTION)
    assert any("SQL" in r for r in sections["required"])
    assert any("Airflow" in r for r in sections["desirable"])
    assert not any("Vale refeição" in r for r in sections["required"] + sections["desirable"])
    req = extract_job_requirements("Analista de Dados", DESCRIPTION)
    assert {"SQL", "Python", "Power BI"} <= set(req["skills_required"])
    assert {"Airflow", "AWS"} <= set(req["skills_desirable"])
    assert "Airflow" not in req["skills_required"]
    assert req["years_required"] == 3
    assert req["education"] == "superior"
    assert req["languages"][0]["name"] == "Inglês" and req["languages"][0]["level"] == 3


def test_years_and_education_detection():
    assert detect_years_required("Minimum 5 years of experience with Go") == 5
    assert detect_years_required("Desejável experiência") is None
    assert detect_education("Bachelor's degree in Computer Science") == "superior"
    assert detect_education("Mestrado em Estatística") == "mestrado"


def test_search_result_parsing_linkedin_and_listing_rejection():
    hit = SearchHit(title="Empresa Alfa contratando Analista de Dados em São Paulo, SP | LinkedIn",
                    url="https://br.linkedin.com/jobs/view/analista-de-dados-at-empresa-alfa-4012345678",
                    snippet="há 2 dias · Requisitos: SQL, Python e Power BI. Modelo híbrido.")
    site = classify_url(hit.url)
    assert site and site.key == "linkedin"
    job = parse_hit(hit, site)
    assert job.title == "Analista de Dados"
    assert job.company == "Empresa Alfa"
    assert job.location.startswith("São Paulo")
    assert job.work_mode == "hybrid"
    assert job.posted_at is not None  # "há 2 dias" informado pelo próprio resultado
    assert job.data_quality == "partial"
    # páginas de listagem não são vagas
    assert classify_url("https://br.linkedin.com/jobs/analista-de-dados-vagas") is None
    assert classify_url("https://www.vagas.com.br/vagas-de-analista") is None
    assert classify_url("https://www.vagas.com.br/vagas/v2734512/analista-de-dados").key == "vagas_com"
    assert classify_url("https://empresa.gupy.io/jobs/8765432?jobBoardSource=gupy_public_page").key == "gupy"
    closed = parse_hit(SearchHit(title="Analista de Dados - Beta | LinkedIn", url="https://www.linkedin.com/jobs/view/4099999999",
                                 snippet="No longer accepting applications"), SITE_BY_KEY["linkedin"])
    assert closed.status == "expired"


def test_relative_dates():
    assert parse_relative_date("3 days ago") is not None
    assert parse_relative_date("há 1 semana") is not None
    assert parse_relative_date("qualquer coisa") is None


def test_salary_from_description_only_on_pay_lines():
    from app.services.normalize import salary_from_description

    s = salary_from_description("Intro.\nThe compensation range is $1,500 - $2,700 USD per month.\nMore text.")
    assert (s.min, s.max, s.currency, s.period) == (1500, 2700, "USD", "month")
    s = salary_from_description("Salário: R$ 6.000 a R$ 8.000 + benefícios")
    assert (s.min, s.max, s.currency) == (6000, 8000, "BRL")
    # valores que não são salário nunca viram salário
    assert salary_from_description("We raised $50M in Series B.") is None
    assert salary_from_description("Benefícios: VR de R$ 800 por mês") is None
    assert salary_from_description(None) is None


def test_stack_outside_requirements_counts_as_desirable():
    from app.services.job_parser import extract_job_requirements

    desc = ("Requirements:\n- You have high standards.\n- You deliver results.\n\n"
            "About us:\n- Golang backend, React front-end\n- Kubernetes\n- AWS")
    r = extract_job_requirements("Software Engineer", desc)
    assert r["skills_required"] == []
    assert {"React", "Kubernetes", "AWS"} <= set(r["skills_desirable"])


def test_supabase_pooler_host_alternatives():
    from app.db.session import candidate_urls

    u = "postgresql://u.ref:p@aws-0-sa-east-1.pooler.supabase.com:6543/postgres"
    c = candidate_urls(u)
    assert c[0] == u and "aws-1-sa-east-1.pooler.supabase.com" in c[1]
    assert candidate_urls("postgresql://a:b@localhost/db") == ["postgresql://a:b@localhost/db"]
