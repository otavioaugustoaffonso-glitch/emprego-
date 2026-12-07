"""Dicionário de competências usado na extração de requisitos e de currículos.

Cada entrada: nome canônico -> lista de variações (já normalizadas, sem acento).
O dicionário é extensível; competências do perfil do usuário também são
pesquisadas dinamicamente nas descrições das vagas.
"""
import re
from functools import lru_cache

from app.services.normalize import norm

TECH_SKILLS: dict[str, list[str]] = {
    # Linguagens
    "Python": ["python"], "Java": ["java"], "JavaScript": ["javascript", "ecmascript"],
    "TypeScript": ["typescript"], "C#": ["c#", "csharp", "c sharp"], "C++": ["c++", "cpp"],
    "C": ["linguagem c"], "Go": ["golang", "go lang"], "Rust": ["rust"], "Ruby": ["ruby"], "PHP": ["php"],
    "Kotlin": ["kotlin"], "Swift": ["swift"], "Scala": ["scala"], "R": ["linguagem r", "r language", "rstudio"],
    "Elixir": ["elixir"], "Dart": ["dart"], "Julia": ["julia"], "VBA": ["vba"], "Shell": ["shell script", "bash"],
    # Dados
    "SQL": ["sql"], "PostgreSQL": ["postgresql", "postgres"], "MySQL": ["mysql"], "SQL Server": ["sql server", "mssql"],
    "Oracle": ["oracle", "pl/sql", "plsql"], "MongoDB": ["mongodb", "mongo"], "Redis": ["redis"],
    "Elasticsearch": ["elasticsearch", "elastic search", "opensearch"], "Cassandra": ["cassandra"],
    "Power BI": ["power bi", "powerbi"], "Tableau": ["tableau"], "Looker": ["looker", "looker studio", "data studio"],
    "Qlik": ["qlik", "qlikview", "qlik sense"], "Excel": ["excel", "planilhas"], "Pandas": ["pandas"], "NumPy": ["numpy"],
    "Spark": ["spark", "pyspark"], "Hadoop": ["hadoop"], "Airflow": ["airflow"], "dbt": ["dbt"], "Kafka": ["kafka"],
    "Databricks": ["databricks"], "Snowflake": ["snowflake"], "BigQuery": ["bigquery", "big query"],
    "Redshift": ["redshift"], "ETL": ["etl", "elt"], "Data Warehouse": ["data warehouse", "dw"],
    "Machine Learning": ["machine learning", "aprendizado de maquina"], "Deep Learning": ["deep learning"],
    "Estatística": ["estatistica", "statistics", "statistical"], "scikit-learn": ["scikit-learn", "sklearn", "scikit learn"],
    "TensorFlow": ["tensorflow"], "PyTorch": ["pytorch"], "LLM": ["llm", "large language model", "genai", "ia generativa", "generative ai"],
    "NLP": ["nlp", "processamento de linguagem natural"], "Data Science": ["data science", "ciencia de dados"],
    # Web / mobile
    "React": ["react", "reactjs", "react.js"], "Next.js": ["next.js", "nextjs"], "Angular": ["angular"],
    "Vue.js": ["vue", "vue.js", "vuejs"], "Node.js": ["node", "node.js", "nodejs"], "Express": ["express.js", "expressjs"],
    "NestJS": ["nestjs", "nest.js"], "Django": ["django"], "Flask": ["flask"], "FastAPI": ["fastapi"],
    "Spring": ["spring", "spring boot", "springboot"], ".NET": [".net", "dotnet", "asp.net", ".net core"],
    "Laravel": ["laravel"], "Rails": ["rails", "ruby on rails"], "HTML": ["html", "html5"], "CSS": ["css", "css3"],
    "Tailwind": ["tailwind", "tailwindcss"], "React Native": ["react native"], "Flutter": ["flutter"],
    "Android": ["android"], "iOS": ["ios"], "GraphQL": ["graphql"], "REST": ["restful", "api rest", "apis rest", "rest api", "rest apis", "apis restful"],
    "Microsserviços": ["microsservicos", "microservices", "microsservico", "microservice"],
    # Cloud / DevOps
    "AWS": ["aws", "amazon web services"], "Azure": ["azure"], "GCP": ["gcp", "google cloud"],
    "Docker": ["docker"], "Kubernetes": ["kubernetes", "k8s"], "Terraform": ["terraform"], "Ansible": ["ansible"],
    "CI/CD": ["ci/cd", "ci cd", "continuous integration", "integracao continua"], "Git": ["git", "github", "gitlab"],
    "Linux": ["linux"], "Jenkins": ["jenkins"], "Observabilidade": ["observabilidade", "observability", "prometheus", "grafana", "datadog"],
    "Segurança da Informação": ["seguranca da informacao", "information security", "infosec", "cybersecurity", "ciberseguranca"],
    # Gestão / negócios
    "Scrum": ["scrum"], "Kanban": ["kanban"], "Metodologias Ágeis": ["agil", "ageis", "agile", "metodologias ageis"],
    "PMBOK": ["pmbok"], "PMP": ["pmp"], "Gestão de Projetos": ["gestao de projetos", "project management", "gerenciamento de projetos"],
    "Jira": ["jira"], "Confluence": ["confluence"], "SAP": ["sap"], "Salesforce": ["salesforce"], "TOTVS": ["totvs", "protheus"],
    "ERP": ["erp"], "CRM": ["crm"], "Figma": ["figma"], "UX": ["ux", "user experience", "experiencia do usuario"],
    "UI": ["ui design", "user interface"], "Google Analytics": ["google analytics", "ga4"], "SEO": ["seo"],
    "Marketing Digital": ["marketing digital", "digital marketing"], "Contabilidade": ["contabilidade", "accounting", "contabil"],
    "Finanças": ["financas", "finance", "financeiro"], "FP&A": ["fp&a", "fpa", "planejamento financeiro"],
    "IFRS": ["ifrs"], "Auditoria": ["auditoria", "audit"], "Controladoria": ["controladoria", "controllership"],
    "Recrutamento e Seleção": ["recrutamento e selecao", "recruitment", "recrutamento"], "Departamento Pessoal": ["departamento pessoal", "folha de pagamento", "payroll"],
    "Vendas": ["vendas", "sales"], "Negociação": ["negociacao", "negotiation"], "Logística": ["logistica", "logistics", "supply chain"],
    "Testes Automatizados": ["testes automatizados", "automated testing", "test automation", "selenium", "cypress", "pytest", "jest"],
    "QA": ["qa", "quality assurance", "garantia de qualidade"], "Lean": ["six sigma", "lean six sigma", "lean manufacturing"],
    "Atendimento ao Cliente": ["atendimento ao cliente", "customer service", "customer support", "customer success"],
}

SOFT_SKILLS: dict[str, list[str]] = {
    "Comunicação": ["comunicacao", "communication", "comunicativo"],
    "Trabalho em equipe": ["trabalho em equipe", "teamwork", "team player", "colaboracao", "collaboration"],
    "Liderança": ["lideranca", "leadership"],
    "Proatividade": ["proatividade", "proativo", "proactive", "proactivity"],
    "Resolução de problemas": ["resolucao de problemas", "problem solving", "problem-solving", "solucao de problemas"],
    "Pensamento analítico": ["pensamento analitico", "analytical thinking", "analytical skills", "raciocinio logico", "perfil analitico"],
    "Organização": ["organizacao", "organized", "organizado", "organizacional"],
    "Adaptabilidade": ["adaptabilidade", "adaptability", "flexibilidade", "flexibility"],
    "Autonomia": ["autonomia", "autonomy", "self-starter", "autogerenciavel"],
    "Negociação": ["negociacao", "negotiation"],
    "Criatividade": ["criatividade", "creativity", "criativo"],
    "Visão de negócio": ["visao de negocio", "business acumen", "visao estrategica", "strategic thinking"],
    "Gestão do tempo": ["gestao do tempo", "time management"],
    "Empatia": ["empatia", "empathy"],
    "Atenção aos detalhes": ["atencao aos detalhes", "attention to detail", "detail-oriented", "detail oriented"],
}

LANGUAGES: dict[str, list[str]] = {
    "Inglês": ["ingles", "english"],
    "Espanhol": ["espanhol", "spanish"],
    "Francês": ["frances", "french"],
    "Alemão": ["alemao", "german"],
    "Italiano": ["italiano", "italian"],
    "Português": ["portugues", "portuguese"],
    "Mandarim": ["mandarim", "mandarin", "chines", "chinese"],
    "Japonês": ["japones", "japanese"],
}

LANGUAGE_LEVELS = [
    ("basico", 1, ["basico", "basic", "elementary", "iniciante"]),
    ("intermediario", 2, ["intermediario", "intermediate", "conversacao", "conversational"]),
    ("avancado", 3, ["avancado", "advanced", "upper intermediate", "upper-intermediate", "professional working"]),
    ("fluente", 4, ["fluente", "fluent", "fluencia", "fluency", "nativo", "native", "bilingue", "bilingual", "proficient", "c1", "c2"]),
]


def language_level_value(level: str | None) -> int:
    """Nível (1-4) da primeira expressão de nível encontrada no texto."""
    n = norm(level)
    best: tuple[int, int] | None = None
    for _, val, words in LANGUAGE_LEVELS:
        for w in words:
            i = n.find(w)
            if i >= 0 and (best is None or i < best[0]):
                best = (i, val)
    if best:
        return best[1]
    return 2 if n else 0


@lru_cache(maxsize=4)
def _compiled(dictionary_id: str) -> list[tuple[str, re.Pattern]]:
    dictionary = {"tech": TECH_SKILLS, "soft": SOFT_SKILLS, "lang": LANGUAGES}[dictionary_id]
    out = []
    for canonical, variants in dictionary.items():
        alts = "|".join(sorted({re.escape(norm(v)) for v in variants + [canonical] if norm(v)}, key=len, reverse=True))
        out.append((canonical, re.compile(r"(?<![a-z0-9#+.])(" + alts + r")(?![a-z0-9#+])")))
    return out


AMBIGUOUS = {"Go", "R", "C", "Swift", "Rust", "Julia", "Dart", "Git", "ML", "UI", "Lean", "ETL"}


def find_skills(text: str | None, kind: str = "tech", extra: list[str] | None = None) -> list[str]:
    """Encontra competências (canônicas) num texto. `extra` = termos livres do perfil do usuário."""
    if not text:
        return []
    t = " " + norm(text) + " "
    found: list[str] = []
    for canonical, pattern in _compiled(kind):
        if pattern.search(t):
            found.append(canonical)
    for term in extra or []:
        nt = norm(term)
        if nt and len(nt) > 1 and re.search(r"(?<![a-z0-9#+])" + re.escape(nt) + r"(?![a-z0-9#+])", t):
            canon = canonical_skill(term) or term
            if canon not in found:
                found.append(canon)
    return found


def canonical_skill(term: str) -> str | None:
    nt = norm(term)
    for dictionary in (TECH_SKILLS, SOFT_SKILLS, LANGUAGES):
        for canonical, variants in dictionary.items():
            if nt == norm(canonical) or nt in {norm(v) for v in variants}:
                return canonical
    return None


def same_skill(a: str, b: str) -> bool:
    ca, cb = canonical_skill(a) or norm(a), canonical_skill(b) or norm(b)
    return norm(ca) == norm(cb)
