"""Extração de requisitos de vagas por regras (sem IA).

Separa requisitos obrigatórios de desejáveis a partir dos títulos de seção
mais comuns em português e inglês. Quando a descrição não tem seções, as
linhas do texto inteiro são analisadas como "não classificadas".
"""
from __future__ import annotations

import re
from typing import Any

from app.services.normalize import norm
from app.services.skills import LANGUAGES, find_skills, language_level_value

REQUIRED_HEADINGS = [
    "requisitos obrigatorios", "requisitos", "pre-requisitos", "pre requisitos", "qualificacoes", "o que esperamos",
    "o que buscamos", "o que voce precisa", "o que precisamos", "voce precisa ter", "requirements", "required",
    "qualifications", "minimum qualifications", "basic qualifications", "must have", "must-have", "what you need",
    "what we're looking for", "what we are looking for", "who you are", "you have", "skills", "competencias",
    "conhecimentos necessarios", "perfil", "seu perfil", "about you", "you bring", "what you bring",
]
DESIRABLE_HEADINGS = [
    "diferenciais", "desejavel", "desejaveis", "requisitos desejaveis", "sera um diferencial", "seria legal",
    "nice to have", "nice-to-have", "bonus", "bonus points", "preferred", "preferred qualifications", "plus",
    "pontos extras", "it's a plus", "extra points", "good to have",
]
OTHER_HEADINGS = [
    "responsabilidades", "atividades", "atribuicoes", "o que voce vai fazer", "responsibilities", "what you'll do",
    "what you will do", "beneficios", "benefits", "sobre a empresa", "sobre nos", "about us", "about the company",
    "about the role", "sobre a vaga", "informacoes adicionais", "etapas do processo", "local de trabalho",
    "remuneracao", "compensation", "perks", "why join", "our offer", "we offer", "oferecemos",
]

INLINE_DESIRABLE = re.compile(r"\b(diferencial|desejavel|desejaveis|plus|nice to have|preferred|preferably|bonus|sera um diferencial|e um diferencial)\b")
INLINE_REQUIRED = re.compile(r"\b(obrigatorio|obrigatoria|imprescindivel|essencial|required|must|necessario|indispensavel)\b")


def _heading_kind(line: str) -> str | None:
    n = norm(line).rstrip(":").strip()
    if not n or len(n) > 70:
        return None
    # cabeçalho = linha curta, normalmente termina com ":" ou é só o título
    for h in DESIRABLE_HEADINGS:
        if n == h or n.startswith(h + " ") or n.endswith(" " + h):
            return "desirable"
    for h in REQUIRED_HEADINGS:
        if n == h or n.startswith(h + " ") or n.endswith(" " + h) or (h in n and len(n) < 40 and line.strip().endswith(":")):
            return "required"
    for h in OTHER_HEADINGS:
        if n == h or n.startswith(h) or (h in n and len(n) < 40):
            return "other"
    return None


def split_requirements(description: str | None) -> dict[str, list[str]]:
    """Retorna {"required": [...], "desirable": [...], "unclassified": [...]}."""
    result: dict[str, list[str]] = {"required": [], "desirable": [], "unclassified": []}
    if not description:
        return result
    lines = [l.strip(" •-*·\t") for l in re.split(r"\n|(?<=[.;])\s+(?=[A-ZÁÉÍÓÚ•])", description)]
    current: str | None = None
    for line in lines:
        if not line:
            continue
        kind = _heading_kind(line)
        if kind:
            current = kind
            continue
        if len(line) < 3 or len(line) > 400:
            continue
        n = norm(line)
        if current in ("required", "desirable"):
            bucket = current
            if current == "required" and INLINE_DESIRABLE.search(n):
                bucket = "desirable"
            result[bucket].append(line)
        elif current is None:
            if INLINE_DESIRABLE.search(n):
                result["desirable"].append(line)
            elif INLINE_REQUIRED.search(n) or re.search(r"\b(experiencia|conhecimento|formacao|graduacao|experience|knowledge|degree)\b", n):
                result["unclassified"].append(line)
    for k in result:
        result[k] = result[k][:40]
    return result


EDUCATION_LEVELS = {
    "fundamental": 1, "medio": 2, "tecnico": 3, "superior_cursando": 4, "superior": 5,
    "pos_graduacao": 6, "mestrado": 7, "doutorado": 8,
}
EDUCATION_LABELS = {
    "fundamental": "Ensino fundamental", "medio": "Ensino médio", "tecnico": "Curso técnico",
    "superior_cursando": "Superior (cursando)", "superior": "Ensino superior", "pos_graduacao": "Pós-graduação / MBA",
    "mestrado": "Mestrado", "doutorado": "Doutorado",
}


def detect_education(text: str | None) -> str | None:
    n = norm(text)
    if not n:
        return None
    rules = [
        (r"\b(doutorado|phd|ph\.d|doctorate)\b", "doutorado"),
        (r"\b(mestrado|master'?s degree|masters degree|msc|m\.sc)\b", "mestrado"),
        (r"\b(pos graduacao|pos-graduacao|especializacao|mba)\b", "pos_graduacao"),
        (r"\b(cursando (o )?ensino superior|cursando graduacao|graduacao em andamento|superior incompleto|cursando)\b", "superior_cursando"),
        (r"\b(ensino superior|superior completo|graduacao|graduado|formacao superior|bacharel|bacharelado|licenciatura|tecnologo|bachelor'?s|bachelor|degree in|university degree|college degree|bs/ba|b\.s\.)\b", "superior"),
        (r"\b(curso tecnico|tecnico em)\b", "tecnico"),
        (r"\b(ensino medio|segundo grau|high school)\b", "medio"),
    ]
    for pattern, level in rules:
        if re.search(pattern, n):
            return level
    return None


def detect_years_required(text: str | None) -> float | None:
    n = norm(text)
    if not n:
        return None
    patterns = [
        r"(\d{1,2})\s*\+?\s*(?:a|-|ate)?\s*\d{0,2}\s*(?:anos|years|yrs)\s*(?:de|of)?\s*(?:experiencia|experience|atuacao|of professional|professional|working|hands-on|in|em|na|no|como)",
        r"(?:experiencia|experience)\s*(?:minima)?\s*(?:de|of)\s*(\d{1,2})\s*\+?\s*(?:anos|years)",
        r"(?:minimo|at least|minimum|pelo menos)\s*(?:de)?\s*(\d{1,2})\s*\+?\s*(?:anos|years)",
    ]
    values = []
    for p in patterns:
        for m in re.finditer(p, n):
            try:
                v = float(m.group(1))
            except ValueError:
                continue
            if 0 < v <= 25:
                values.append(v)
    return min(values) if values else None


def detect_languages(text: str | None) -> list[dict[str, Any]]:
    """Idiomas exigidos com nível, ex.: [{"name": "Inglês", "level": 3, "required": True}]."""
    n = norm(text)
    if not n:
        return []
    out = []
    for name, variants in LANGUAGES.items():
        if name == "Português":
            continue
        for v in variants:
            m = re.search(r"(?<![a-z])" + re.escape(v) + r"(?![a-z])", n)
            if m:
                window = n[max(0, m.start() - 50): m.end() + 60]
                level = language_level_value(window)
                desirable = bool(INLINE_DESIRABLE.search(window))
                out.append({"name": name, "level": level or 2, "required": not desirable})
                break
    return out


def extract_job_requirements(title: str, description: str | None, extra_terms: list[str] | None = None) -> dict[str, Any]:
    """Estrutura os requisitos de uma vaga por regras."""
    sections = split_requirements(description)
    req_text = "\n".join(sections["required"] + sections["unclassified"])
    des_text = "\n".join(sections["desirable"])
    full = "\n".join(filter(None, [title, description or ""]))

    skills_required = find_skills(req_text, "tech", extra_terms)
    skills_desirable = [s for s in find_skills(des_text, "tech", extra_terms) if s not in skills_required]
    if not sections["required"] and not sections["desirable"] and not sections["unclassified"]:
        # Sem seções: tudo que aparece no texto é considerado requisito não classificado
        skills_required = find_skills(full, "tech", extra_terms)
    elif not skills_required and not skills_desirable:
        # As seções encontradas não citam tecnologias, mas a descrição cita (ex.: "Technical Stack:" fora
        # de um cabeçalho de requisitos). Tratamos como desejáveis: são citadas, não exigidas explicitamente.
        skills_desirable = find_skills(full, "tech", extra_terms)
    return {
        "required": sections["required"],
        "desirable": sections["desirable"],
        "unclassified": sections["unclassified"],
        "skills_required": skills_required,
        "skills_desirable": skills_desirable,
        "soft_skills": find_skills(full, "soft"),
        "years_required": detect_years_required(req_text or full),
        "education": detect_education(req_text or full),
        "languages": detect_languages(full),
        "extracted_by": "rules",
    }
