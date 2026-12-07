"""Motor de compatibilidade por regras (determinístico, transparente e configurável).

Cada dimensão recebe uma nota 0-100 ou None ("não avaliada" por falta de dado na vaga).
A nota final é a média ponderada SOMENTE das dimensões avaliadas; a cobertura
(soma dos pesos avaliados) define o nível de confiança exibido ao usuário.
Requisitos obrigatórios e desejáveis são tratados separadamente.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from rapidfuzz import fuzz

from app.services.job_parser import EDUCATION_LABELS, EDUCATION_LEVELS, detect_education, detect_languages, detect_years_required, extract_job_requirements
from app.services.normalize import (
    SENIORITY_ORDER,
    detect_seniority,
    monthly_value,
    norm,
    normalize_company,
    normalize_title,
    seniority_from_years,
)
from app.services.queries import english_variants
from app.services.skills import find_skills, language_level_value, same_skill

DEFAULT_WEIGHTS: dict[str, float] = {
    "title": 22, "technical": 22, "experience": 10, "seniority": 6, "education": 7, "location": 8,
    "modality": 8, "salary": 6, "languages": 5, "soft_skills": 3, "contract": 3,
}
DIMENSION_LABELS = {
    "title": "Compatibilidade do cargo", "technical": "Competências técnicas", "experience": "Experiência",
    "seniority": "Senioridade", "education": "Formação acadêmica", "location": "Localização", "modality": "Modalidade",
    "salary": "Faixa salarial", "languages": "Idiomas", "soft_skills": "Competências comportamentais", "contract": "Tipo de contrato",
}
LEVEL_LABEL = {1: "básico", 2: "intermediário", 3: "avançado", 4: "fluente"}
MODE_LABEL = {"remote": "remoto", "hybrid": "híbrido", "onsite": "presencial"}


@dataclass
class MatchResult:
    score: int
    breakdown: dict[str, Any]
    requirements: list[dict[str, Any]]
    missing_skills: list[dict[str, Any]]
    positives: list[str]
    difficulties: list[str]
    explanation: str
    confidence: str
    coverage: float
    excluded: bool = False
    excluded_reason: str | None = None
    resume_keywords: list[dict[str, str]] = field(default_factory=list)
    extracted: dict[str, Any] = field(default_factory=dict)

    def analysis(self) -> dict[str, Any]:
        return {
            "requirements": self.requirements, "missing_skills": self.missing_skills, "positives": self.positives,
            "difficulties": self.difficulties, "confidence": self.confidence, "coverage": self.coverage,
            "resume_keywords": self.resume_keywords, "extracted": self.extracted,
        }


def _profile_skills(p: dict) -> list[str]:
    items = list(p.get("technical_skills") or []) + list(p.get("tools") or []) + list(p.get("certifications") or [])
    return [s for s in items if s]


def _has_skill(skill: str, owned: list[str]) -> bool:
    return any(same_skill(skill, o) for o in owned)


STOP = {"de", "da", "do", "das", "dos", "e", "em", "para", "com", "of", "and", "the", "for", "in", "a", "o", "-", "|", "/", "&"}


def _strip_stop(text: str) -> str:
    return " ".join(w for w in text.split() if w not in STOP)


def _title_score(job_title: str, p: dict) -> int | None:
    desired = list(p.get("desired_titles") or [])
    current = p.get("current_title")
    if not desired and not current:
        return None
    jt = normalize_title(job_title)
    jt_core = re.sub(r"\b(jr|junior|pleno|pl|sr|senior|i{1,3}|iv|lead|staff|principal|especialista|estagiario|estagio|trainee|intern)\b", " ", jt)
    jt_core = _strip_stop(jt_core)
    best = 0.0
    candidates = [(t, 1.0) for t in desired] + ([(current, 0.85)] if current else [])
    for title, factor in candidates:
        for variant in english_variants(title):
            v = _strip_stop(normalize_title(variant))
            if not v:
                continue
            s1 = fuzz.token_set_ratio(v, jt_core)
            s2 = fuzz.token_sort_ratio(v, jt_core)
            # o cargo desejado aparece como expressão contígua no título da vaga
            contains = re.search(r"(?<![a-z0-9])" + re.escape(v) + r"(?![a-z0-9])", jt_core) is not None
            s = max(s1 * 0.25 + s2 * 0.75, 95 if contains else 0)
            best = max(best, s * factor)
    return int(round(min(best, 100)))


def _seniority_index(level: str | None) -> int | None:
    return SENIORITY_ORDER.index(level) if level in SENIORITY_ORDER else None


def compute_match(profile: dict, job: dict, weights: dict | None = None) -> MatchResult:
    """profile: dict do ProfessionalProfile (+ blocked_companies); job: dict do Job."""
    w = {**DEFAULT_WEIGHTS, **{k: float(v) for k, v in (weights or {}).items() if k in DEFAULT_WEIGHTS}}
    title = job.get("title") or ""
    description = job.get("description") or ""
    full_text = f"{title}\n{description}"
    owned = _profile_skills(p := profile)
    # Extração recalculada com os termos do perfil (barata e sempre consistente)
    req = extract_job_requirements(title, description, owned)
    dims: dict[str, dict[str, Any]] = {}
    positives: list[str] = []
    difficulties: list[str] = []

    def put(key: str, score: float | None, detail: str) -> None:
        dims[key] = {"label": DIMENSION_LABELS[key], "score": None if score is None else int(round(max(0, min(100, score)))),
                     "weight": w[key], "detail": detail}

    # --- exclusões (palavras proibidas / empresas bloqueadas)
    excluded_reason = None
    ntext = norm(full_text)
    for kw in p.get("keywords_excluded") or []:
        nk = norm(kw)
        if nk and re.search(r"(?<![a-z0-9])" + re.escape(nk) + r"(?![a-z0-9])", ntext):
            excluded_reason = f"Contém palavra-chave excluída: '{kw}'"
            break
    company_n = normalize_company(job.get("company_name"))
    if not excluded_reason and company_n:
        for blocked in p.get("blocked_companies") or []:
            if normalize_company(blocked) and normalize_company(blocked) == company_n:
                excluded_reason = f"Empresa na lista de exclusão: {job.get('company_name')}"

    # --- cargo
    ts = _title_score(title, p)
    put("title", ts, f"Título '{title}' comparado aos cargos desejados" if ts is not None else "Nenhum cargo desejado cadastrado")
    if ts is not None and ts >= 80:
        positives.append("O título da vaga corresponde a um dos cargos desejados.")

    # --- competências técnicas
    rs, ds = req.get("skills_required") or [], req.get("skills_desirable") or []
    met_r = [s for s in rs if _has_skill(s, owned)]
    met_d = [s for s in ds if _has_skill(s, owned)]
    if rs or ds:
        r_ratio = len(met_r) / len(rs) if rs else None
        d_ratio = len(met_d) / len(ds) if ds else None
        if r_ratio is not None and d_ratio is not None:
            tech = 100 * (0.85 * r_ratio + 0.15 * d_ratio)
        elif r_ratio is not None:
            tech = 100 * r_ratio
        else:
            tech = 60 + 40 * (d_ratio or 0)
        put("technical", tech, f"Obrigatórias: {len(met_r)}/{len(rs)} atendidas; desejáveis: {len(met_d)}/{len(ds)}")
        if met_r:
            positives.append("Você domina competências exigidas: " + ", ".join(met_r[:8]) + ".")
    else:
        put("technical", None, "A vaga não lista competências técnicas reconhecíveis")
    missing = [{"skill": s, "type": "obrigatória"} for s in rs if s not in met_r] + [{"skill": s, "type": "desejável"} for s in ds if s not in met_d]
    if any(m["type"] == "obrigatória" for m in missing):
        difficulties.append("Competências obrigatórias que faltam no seu perfil: " + ", ".join(m["skill"] for m in missing if m["type"] == "obrigatória") + ".")

    # --- experiência
    yrs_req = req.get("years_required")
    yrs = p.get("years_experience")
    if yrs_req and yrs is not None:
        put("experience", 100 if yrs >= yrs_req else 100 * yrs / yrs_req, f"Exige {yrs_req:g} anos; você tem {yrs:g}")
        if yrs >= yrs_req:
            positives.append(f"Sua experiência ({yrs:g} anos) atende ao mínimo pedido ({yrs_req:g} anos).")
        else:
            difficulties.append(f"A vaga pede {yrs_req:g} anos de experiência e você informou {yrs:g}.")
    else:
        put("experience", None, "Tempo de experiência não informado na vaga" if not yrs_req else "Informe seu tempo de experiência no perfil")

    # --- senioridade
    job_level = job.get("seniority") or detect_seniority(title, description)
    my_level = p.get("seniority") or seniority_from_years(yrs)
    ji, mi = _seniority_index(job_level), _seniority_index(my_level)
    if ji is not None and mi is not None:
        diff = abs(ji - mi)
        put("seniority", {0: 100, 1: 60, 2: 25}.get(diff, 0), f"Vaga: {job_level}; você: {my_level}")
        if diff >= 2:
            difficulties.append(f"Senioridade diferente da sua (vaga {job_level}, você {my_level}).")
    else:
        put("seniority", None, "Senioridade não identificada")

    # --- formação
    edu_req = req.get("education")
    my_edu = p.get("education_level")
    if edu_req and my_edu:
        a, b = EDUCATION_LEVELS.get(my_edu, 0), EDUCATION_LEVELS.get(edu_req, 0)
        put("education", 100 if a >= b else (60 if b - a == 1 else 20), f"Exige {EDUCATION_LABELS.get(edu_req)}; você: {EDUCATION_LABELS.get(my_edu)}")
        if a < b:
            difficulties.append(f"Formação exigida: {EDUCATION_LABELS.get(edu_req)}.")
    else:
        put("education", None, "Formação não exigida explicitamente" if not edu_req else "Informe sua formação no perfil")

    # --- modalidade
    modes = p.get("work_modes") or []
    jm = job.get("work_mode")
    if modes and jm:
        if jm in modes:
            sc = 100
        elif jm == "hybrid" and "remote" in modes:
            sc = 40
        elif jm == "remote":
            sc = 70
        else:
            sc = 0
        put("modality", sc, f"Vaga {MODE_LABEL.get(jm, jm)}; preferências: {', '.join(MODE_LABEL.get(m, m) for m in modes)}")
        if sc == 100:
            positives.append(f"Modalidade {MODE_LABEL.get(jm)} está entre suas preferências.")
        elif sc <= 40:
            difficulties.append(f"Modalidade {MODE_LABEL.get(jm)} não está entre suas preferências.")
    else:
        put("modality", None, "Modalidade não informada na vaga" if not jm else "Defina suas modalidades preferidas")

    # --- localização
    loc_score, loc_detail = _location_score(p, job)
    put("location", loc_score, loc_detail)
    if loc_score is not None and loc_score < 40:
        difficulties.append(loc_detail + ".")

    # --- salário
    sal_score, sal_detail = _salary_score(p, job)
    put("salary", sal_score, sal_detail)
    if sal_score is not None and sal_score >= 85:
        positives.append("A faixa salarial informada atende ao seu salário ideal ou mínimo.")
    elif sal_score is not None and sal_score < 60:
        difficulties.append("Salário informado abaixo do seu mínimo desejado.")

    # --- idiomas
    langs = req.get("languages") or []
    mine = {norm(l.get("name")): language_level_value(l.get("level")) for l in (p.get("languages") or []) if l.get("name")}
    lang_items = []
    if langs:
        vals = []
        for l in langs:
            have = mine.get(norm(l["name"]), 0) or mine.get(norm({"Inglês": "ingles", "Espanhol": "espanhol"}.get(l["name"], l["name"])), 0)
            needed = l.get("level") or 2
            v = 1.0 if have >= needed else (0.5 if have > 0 else 0.0)
            weight = 1.0 if l.get("required") else 0.4
            vals.append((v, weight))
            lang_items.append(f"{l['name']} {LEVEL_LABEL.get(needed, '')}{' (desejável)' if not l.get('required') else ''}")
            if v < 1 and l.get("required"):
                difficulties.append(f"Idioma exigido: {l['name']} {LEVEL_LABEL.get(needed, '')}.")
        put("languages", 100 * sum(v * wt for v, wt in vals) / sum(wt for _, wt in vals), "Exigidos: " + ", ".join(lang_items))
    else:
        put("languages", None, "Nenhum idioma exigido explicitamente")

    # --- comportamentais
    soft = req.get("soft_skills") or []
    my_soft = p.get("soft_skills") or []
    if soft and my_soft:
        met_s = [s for s in soft if _has_skill(s, my_soft)]
        put("soft_skills", 100 * len(met_s) / len(soft), f"{len(met_s)}/{len(soft)} competências comportamentais citadas")
    else:
        put("soft_skills", None, "Sem dados suficientes")

    # --- contrato
    ct = job.get("contract_type")
    wanted = p.get("contract_types") or []
    if ct and wanted:
        ok = ct in wanted or (ct == "full_time" and any(c in wanted for c in ("clt", "pj")))
        put("contract", 100 if ok else 20, f"Contrato {ct}; aceitos: {', '.join(wanted)}")
        if not ok:
            difficulties.append(f"Tipo de contrato ({ct}) fora das suas preferências.")
    else:
        put("contract", None, "Tipo de contrato não informado")

    # --- nota final
    evaluated = {k: d for k, d in dims.items() if d["score"] is not None and d["weight"] > 0}
    total_w = sum(d["weight"] for d in dims.values() if d["weight"] > 0) or 1
    ev_w = sum(d["weight"] for d in evaluated.values())
    score = sum(d["score"] * d["weight"] for d in evaluated.values()) / ev_w if ev_w else 0
    coverage = round(ev_w / total_w, 2)
    if ts is not None and ts < 60:
        score = min(score, ts * 0.9)  # cargo incompatível limita a nota
    # palavras-chave obrigatórias / desejáveis
    missing_kw = [k for k in (p.get("keywords_required") or []) if norm(k) and norm(k) not in ntext]
    if missing_kw:
        score *= 0.75
        difficulties.append("Palavras-chave obrigatórias ausentes: " + ", ".join(missing_kw) + ".")
    bonus_kw = [k for k in (p.get("keywords_desired") or []) if norm(k) and norm(k) in ntext]
    if bonus_kw:
        score = min(100, score + min(5, 2 * len(bonus_kw)))
        positives.append("Contém palavras-chave desejadas: " + ", ".join(bonus_kw) + ".")
    if job.get("data_quality") == "partial":
        coverage = min(coverage, 0.5)
    confidence = "alta" if coverage >= 0.6 else ("média" if coverage >= 0.35 else "baixa")
    if job.get("status") == "expired":
        difficulties.append("A vaga parece encerrada na fonte.")

    requirements = _requirement_items(req, owned, p, yrs)
    result = MatchResult(
        score=0 if excluded_reason else int(round(score)), breakdown=dims, requirements=requirements, missing_skills=missing,
        positives=positives, difficulties=difficulties, explanation="", confidence=confidence, coverage=coverage,
        excluded=bool(excluded_reason), excluded_reason=excluded_reason,
        resume_keywords=_resume_keywords(rs + ds, owned, p.get("resume_text")),
        extracted={k: req.get(k) for k in ("skills_required", "skills_desirable", "years_required", "education", "languages", "soft_skills")}
        | {"seniority": job_level},
    )
    result.explanation = _explain(result, job)
    return result


def _location_score(p: dict, job: dict) -> tuple[float | None, str]:
    jm = job.get("work_mode")
    loc = job.get("location") or ""
    nloc = norm(loc)
    my_country = norm(p.get("country") or "brasil")
    if jm == "remote":
        restricted = re.search(r"\b(usa|us only|united states|canada|uk|europe|eu|emea|germany|apac|india)\b", nloc)
        allowed = re.search(r"\b(worldwide|anywhere|global|latam|latin america|americas|brazil|brasil|south america)\b", nloc)
        if restricted and not allowed and my_country in ("brasil", "brazil"):
            return 30, f"Vaga remota restrita a: {loc}"
        return 100, "Vaga remota" + (f" ({loc})" if loc else "")
    if not loc and not job.get("city"):
        return None, "Local não informado na vaga"
    city = norm(job.get("city")) or nloc
    my_city, my_state = norm(p.get("city")), (p.get("state") or "").upper()
    if my_city and my_city in city:
        return 100, f"Mesma cidade ({loc})"
    if my_state and (job.get("state") == my_state or re.search(r"\b" + my_state.lower() + r"\b", nloc)):
        return 65 if (p.get("max_commute_km") or 0) >= 50 else 55, f"Mesmo estado ({loc})"
    country = norm(job.get("country"))
    if country and country not in ("brasil", "brazil") and my_country in ("brasil", "brazil"):
        return (35 if p.get("relocation_available") else 5), f"Vaga em outro país ({loc})"
    if p.get("relocation_available"):
        return 50, f"Outra cidade ({loc}); você aceita mudança"
    return 15, f"Outra cidade ({loc})"


def _salary_score(p: dict, job: dict) -> tuple[float | None, str]:
    smin, sideal = p.get("salary_min"), p.get("salary_ideal")
    jmin, jmax = job.get("salary_min"), job.get("salary_max")
    if not (jmin or jmax):
        return None, "Salário não informado na vaga"
    if not (smin or sideal):
        return None, "Defina sua pretensão salarial"
    cur = job.get("salary_currency")
    mine_cur = p.get("salary_currency") or "BRL"
    if cur and cur != mine_cur:
        return None, f"Salário em {cur} (sua pretensão em {mine_cur}); não comparado"
    top = monthly_value(jmax or jmin, job.get("salary_period"))
    smin = smin or sideal
    sideal = sideal or smin
    if top >= sideal:
        return 100, f"Até {top:,.0f}/mês ≥ ideal ({sideal:,.0f})".replace(",", ".")
    if top >= smin:
        frac = (top - smin) / (sideal - smin) if sideal > smin else 1
        return 70 + 30 * frac, f"Até {top:,.0f}/mês, entre mínimo e ideal".replace(",", ".")
    return max(0, 60 * top / smin), f"Até {top:,.0f}/mês, abaixo do mínimo ({smin:,.0f})".replace(",", ".")


def _requirement_items(req: dict, owned: list[str], p: dict, yrs: float | None) -> list[dict[str, Any]]:
    items = []
    mine_langs = {norm(l.get("name")): language_level_value(l.get("level")) for l in (p.get("languages") or []) if l.get("name")}
    for kind, label in (("required", "obrigatório"), ("desirable", "desejável"), ("unclassified", "não classificado")):
        for line in (req.get(kind) or [])[:25]:
            skills = find_skills(line, "tech", owned)
            status, evidence = "unknown", ""
            if skills:
                have = [s for s in skills if _has_skill(s, owned)]
                status = "met" if len(have) == len(skills) else ("partial" if have else "unmet")
                evidence = ("Você tem: " + ", ".join(have)) if have else ("Falta: " + ", ".join(skills))
            else:
                yr = detect_years_required(line)
                edu = detect_education(line)
                langs = detect_languages(line)
                if yr and yrs is not None:
                    status = "met" if yrs >= yr else ("partial" if yrs >= yr * 0.6 else "unmet")
                    evidence = f"Você informou {yrs:g} anos"
                elif edu and p.get("education_level"):
                    a, b = EDUCATION_LEVELS.get(p["education_level"], 0), EDUCATION_LEVELS.get(edu, 0)
                    status = "met" if a >= b else ("partial" if b - a == 1 else "unmet")
                    evidence = f"Sua formação: {EDUCATION_LABELS.get(p['education_level'])}"
                elif langs:
                    l = langs[0]
                    have = mine_langs.get(norm(l["name"]), 0)
                    status = "met" if have >= l["level"] else ("partial" if have else "unmet")
                    evidence = f"Seu nível: {LEVEL_LABEL.get(have, 'não informado')}"
            items.append({"text": line, "type": label, "status": status, "evidence": evidence})
    return items


def _resume_keywords(job_skills: list[str], owned: list[str], resume_text: str | None) -> list[dict[str, str]]:
    out = []
    nr = norm(resume_text) if resume_text else ""
    for s in dict.fromkeys(job_skills):
        if _has_skill(s, owned):
            if nr and norm(s) not in nr:
                out.append({"keyword": s, "action": "Você tem esta competência, mas ela não aparece no currículo: mencione-a explicitamente."})
        else:
            out.append({"keyword": s, "action": "Competência pedida pela vaga e ausente no perfil: considere desenvolvê-la ou destacar experiências relacionadas."})
    return out[:15]


def _explain(r: MatchResult, job: dict) -> str:
    if r.excluded:
        return f"Vaga desconsiderada: {r.excluded_reason}."
    level = "alta" if r.score >= 80 else "boa" if r.score >= 65 else "moderada" if r.score >= 45 else "baixa"
    top = sorted([d for d in r.breakdown.values() if d["score"] is not None], key=lambda d: -d["score"] * d["weight"])
    strong = [d["label"].lower() for d in top if d["score"] >= 80][:3]
    weak = [d["label"].lower() for d in top if d["score"] < 50][:3]
    parts = [f"Compatibilidade {level} ({r.score}%) com '{job.get('title')}'" + (f" na {job.get('company_name')}" if job.get('company_name') else "") + "."]
    if strong:
        parts.append("Pontos fortes: " + ", ".join(strong) + ".")
    if weak:
        parts.append("Pontos de atenção: " + ", ".join(weak) + ".")
    not_eval = [d["label"].lower() for d in r.breakdown.values() if d["score"] is None]
    if not_eval:
        parts.append(f"Não avaliados por falta de informação: {', '.join(not_eval[:5])} (confiança {r.confidence}).")
    return " ".join(parts)
