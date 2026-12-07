"""Geração automática de consultas a partir do perfil profissional e do perfil de busca."""
from __future__ import annotations

from app.services.normalize import norm
from app.services.sources.base import QueryPlan

# Traduções de cargos comuns PT -> EN (para fontes internacionais)
TITLE_TRANSLATIONS = {
    "analista de dados": ["data analyst"],
    "cientista de dados": ["data scientist"],
    "engenheiro de dados": ["data engineer"],
    "engenheira de dados": ["data engineer"],
    "engenheiro de software": ["software engineer"],
    "engenheira de software": ["software engineer"],
    "engenheiro de machine learning": ["machine learning engineer"],
    "desenvolvedor": ["developer", "software engineer"],
    "desenvolvedora": ["developer", "software engineer"],
    "desenvolvedor python": ["python developer", "python engineer"],
    "desenvolvedor java": ["java developer"],
    "desenvolvedor front-end": ["frontend developer", "front-end engineer"],
    "desenvolvedor frontend": ["frontend developer"],
    "desenvolvedor back-end": ["backend developer", "backend engineer"],
    "desenvolvedor backend": ["backend developer", "backend engineer"],
    "desenvolvedor full stack": ["full stack developer", "fullstack engineer"],
    "desenvolvedor fullstack": ["full stack developer"],
    "desenvolvedor mobile": ["mobile developer"],
    "analista de sistemas": ["systems analyst"],
    "analista de bi": ["bi analyst", "business intelligence analyst"],
    "analista de negocios": ["business analyst"],
    "analista financeiro": ["financial analyst"],
    "analista de marketing": ["marketing analyst"],
    "analista de qa": ["qa analyst", "qa engineer"],
    "analista de testes": ["qa engineer", "test analyst"],
    "gerente de projetos": ["project manager"],
    "gerente de produto": ["product manager"],
    "product owner": ["product owner"],
    "designer de produto": ["product designer"],
    "designer ux": ["ux designer"],
    "designer ui/ux": ["ui/ux designer", "product designer"],
    "arquiteto de software": ["software architect"],
    "arquiteto de solucoes": ["solutions architect"],
    "engenheiro devops": ["devops engineer"],
    "analista de suporte": ["support analyst", "technical support"],
    "suporte tecnico": ["technical support"],
    "analista de seguranca da informacao": ["security analyst"],
    "contador": ["accountant"],
    "analista contabil": ["accountant", "accounting analyst"],
    "analista de rh": ["hr analyst"],
    "recrutador": ["recruiter"],
    "tech recruiter": ["tech recruiter"],
    "customer success": ["customer success"],
    "atendimento ao cliente": ["customer support"],
    "redator": ["copywriter", "content writer"],
    "scrum master": ["scrum master"],
}


def english_variants(title: str) -> list[str]:
    """Retorna o título + traduções conhecidas (sem duplicar)."""
    n = norm(title)
    out = [title]
    for pt, en in TITLE_TRANSLATIONS.items():
        if n == pt or n.startswith(pt + " "):
            suffix = title[len(pt):].strip() if n.startswith(pt + " ") else ""
            out.extend([f"{e} {suffix}".strip() for e in en])
            break
    seen, result = set(), []
    for t in out:
        k = norm(t)
        if k and k not in seen:
            seen.add(k)
            result.append(t)
    return result


def build_plan(professional, search_profile=None, overrides: dict | None = None) -> QueryPlan:
    """Combina perfil profissional + perfil de busca (+ parâmetros da busca manual)."""
    o = overrides or {}
    sp = search_profile
    titles: list[str] = list(o.get("titles") or (sp.titles if sp and sp.titles else []) or [])
    if not titles and professional is not None:
        titles = list(professional.desired_titles or [])
        if not titles and professional.current_title:
            titles = [professional.current_title]
    keywords: list[str] = list(o.get("keywords") or (sp.keywords if sp and sp.keywords else []) or [])
    if not keywords and professional is not None:
        keywords = list(professional.keywords_required or [])[:3]
    locations: list[str] = list(o.get("locations") or (sp.locations if sp and sp.locations else []) or [])
    if not locations and professional is not None and professional.city:
        locations = [", ".join(filter(None, [professional.city, professional.state]))]
    remote_only = bool(o.get("remote_only", sp.remote_only if sp else False))
    if professional is not None and professional.work_modes == ["remote"]:
        remote_only = True
    international = bool(o.get("international", sp.international if sp else False))
    companies = list(o.get("companies") or (sp.companies if sp and sp.companies else []) or [])
    excluded = list(professional.keywords_excluded or []) if professional is not None else []
    country = "br"
    if professional is not None and professional.country and norm(professional.country) not in ("brasil", "brazil", "br"):
        country = norm(professional.country)[:2]
    titles = list(dict.fromkeys([t.strip() for t in titles if t and t.strip()]))
    return QueryPlan(
        titles=titles[:6], keywords=list(dict.fromkeys(keywords))[:6], locations=locations[:3], remote_only=remote_only,
        international=international, companies=companies[:10], excluded_keywords=excluded,
        max_queries=int(o.get("max_queries") or (sp.max_queries_per_source if sp else 4) or 4), country_code=country,
    )


def keyword_combinations(plan: QueryPlan) -> list[str]:
    """Combinações cargo × competência × local/modalidade usadas pelos buscadores."""
    combos: list[str] = []
    for title in plan.titles or plan.keywords:
        base = f'"{title}"'
        if plan.remote_only:
            combos.append(f"{base} remoto")
        elif plan.locations:
            for loc in plan.locations:
                combos.append(f"{base} {loc.split(',')[0].strip()}")
        else:
            combos.append(base)
        for kw in plan.keywords[:2]:
            if norm(kw) not in norm(title):
                combos.append(f"{base} {kw}")
    # Busca por empresa específica: prioriza as combinações com a empresa
    company_combos = []
    for company in plan.companies[:3]:
        company_combos.append(f'"{plan.titles[0]}" "{company}"' if plan.titles else f'"{company}" vaga')
    return list(dict.fromkeys(company_combos + combos))
