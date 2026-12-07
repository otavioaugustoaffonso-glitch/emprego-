"""Importação de currículos (PDF/DOCX) e extração de dados profissionais.

1. Extrai o texto (pypdf / python-docx).
2. Estrutura por regras (seções, datas, competências do dicionário).
3. Se houver IA configurada, refina a estrutura com um prompt de extração.
O resultado é um RASCUNHO: o usuário revisa antes de salvar no perfil.
"""
from __future__ import annotations

import io
import re
from datetime import date
from typing import Any

from app.services.job_parser import detect_education
from app.services.llm.client import LLMClient
from app.services.normalize import detect_seniority, norm, seniority_from_years
from app.services.skills import LANGUAGES, SOFT_SKILLS, TECH_SKILLS, find_skills, language_level_value

MAX_BYTES = 8 * 1024 * 1024


class ResumeError(Exception):
    pass


def extract_text(filename: str, content: bytes) -> str:
    if len(content) > MAX_BYTES:
        raise ResumeError("Arquivo maior que 8 MB.")
    name = filename.lower()
    try:
        if name.endswith(".pdf") or content[:4] == b"%PDF":
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(content))
            text = "\n".join((page.extract_text() or "") for page in reader.pages[:15])
        elif name.endswith(".docx") or content[:2] == b"PK":
            import docx

            document = docx.Document(io.BytesIO(content))
            parts = [p.text for p in document.paragraphs]
            for table in document.tables:
                for row in table.rows:
                    parts.append(" | ".join(c.text for c in row.cells))
            text = "\n".join(parts)
        else:
            raise ResumeError("Formato não suportado. Envie PDF ou DOCX.")
    except ResumeError:
        raise
    except Exception as exc:  # arquivo corrompido/protegido
        raise ResumeError(f"Não foi possível ler o arquivo: {exc.__class__.__name__}") from exc
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if len(text) < 30:
        raise ResumeError("Não foi possível extrair texto (o PDF pode ser uma imagem escaneada).")
    return text


SECTION_PATTERNS = {
    "summary": r"(resumo|resumo profissional|perfil profissional|sobre mim|objetivo|summary|profile|about me|objective)",
    "experience": r"(experi[eê]ncia(s)? profissional(is)?|experi[eê]ncia(s)?|hist[oó]rico profissional|work experience|experience|employment history|professional experience)",
    "education": r"(forma[cç][aã]o acad[eê]mica|forma[cç][aã]o|escolaridade|education|academic background)",
    "courses": r"(cursos( complementares)?|cursos e treinamentos|treinamentos|courses|training)",
    "certifications": r"(certifica[cç][oõ]es|certificados|certifications|licenses)",
    "skills": r"(compet[eê]ncias( t[eé]cnicas)?|habilidades|conhecimentos( t[eé]cnicos)?|skills|technical skills|tecnologias|ferramentas)",
    "languages": r"(idiomas|l[ií]nguas|languages)",
}

MONTHS = {"jan": 1, "fev": 2, "feb": 2, "mar": 3, "abr": 4, "apr": 4, "mai": 5, "may": 5, "jun": 6, "jul": 7, "ago": 8, "aug": 8,
          "set": 9, "sep": 9, "out": 10, "oct": 10, "nov": 11, "dez": 12, "dec": 12}
DATE_TOKEN = r"(?:(?:[a-zç]{3,9}\.?/?\s*(?:de\s*)?)?\d{4}|\d{1,2}/\d{4})"
RANGE_RE = re.compile(r"(" + DATE_TOKEN + r")\s*(?:-|–|—|a|até|to)\s*(" + DATE_TOKEN + r"|atual|atualmente|presente|o momento|hoje|present|current|now)", re.I)


def _parse_month_year(token: str, end: bool = False) -> date | None:
    t = norm(token)
    if re.search(r"(atual|presente|momento|hoje|present|current|now)", t):
        return date.today()
    m = re.search(r"(\d{1,2})/(\d{4})", t)
    if m:
        return date(int(m.group(2)), max(1, min(12, int(m.group(1)))), 1)
    y = re.search(r"(\d{4})", t)
    if not y:
        return None
    month = 12 if end else 1
    mm = re.match(r"([a-z]{3})", t)
    if mm and mm.group(1) in MONTHS:
        month = MONTHS[mm.group(1)]
    year = int(y.group(1))
    if not 1960 <= year <= date.today().year + 1:
        return None
    return date(year, month, 1)


def split_sections(text: str) -> dict[str, str]:
    sections: dict[str, list[str]] = {"header": []}
    current = "header"
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        matched = None
        if len(stripped) <= 45:
            for key, pattern in SECTION_PATTERNS.items():
                if re.fullmatch(pattern + r"\s*:?", stripped, re.I):
                    matched = key
                    break
        if matched:
            current = matched
            sections.setdefault(current, [])
            continue
        sections.setdefault(current, []).append(stripped)
    return {k: "\n".join(v) for k, v in sections.items()}


def parse_experiences(text: str) -> tuple[list[dict[str, Any]], float | None]:
    experiences: list[dict[str, Any]] = []
    intervals: list[tuple[date, date]] = []
    lines = text.splitlines()
    for i, line in enumerate(lines):
        m = RANGE_RE.search(line)
        if not m:
            continue
        start, end = _parse_month_year(m.group(1)), _parse_month_year(m.group(2), end=True)
        if not start or not end or end < start:
            continue
        intervals.append((start, end))
        before = line[: m.start()].strip(" -|–,")
        title_company = before or (lines[i - 1].strip() if i > 0 else "")
        title, company = title_company, None
        parts = re.split(r"\s+(?:-|–|\||@|na|no|at)\s+", title_company, maxsplit=1)
        if len(parts) == 2:
            title, company = parts[0].strip(), parts[1].strip()
        desc = []
        for nxt in lines[i + 1: i + 8]:
            if RANGE_RE.search(nxt):
                break
            desc.append(nxt.strip(" •-*"))
        experiences.append({"title": title[:120], "company": (company or "")[:120] or None, "start": start.isoformat()[:7],
                            "end": "atual" if re.search(r"atual|present|current|now|momento|hoje", m.group(2), re.I) else end.isoformat()[:7],
                            "description": "\n".join(desc)[:800]})
    years = None
    if intervals:
        intervals.sort()
        merged = [list(intervals[0])]
        for s, e in intervals[1:]:
            if s <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], e)
            else:
                merged.append([s, e])
        months = sum((e.year - s.year) * 12 + e.month - s.month for s, e in merged)
        years = round(months / 12, 1)
    return experiences, years


def parse_languages(text: str) -> list[dict[str, Any]]:
    out = []
    n = norm(text)
    for name, variants in LANGUAGES.items():
        for v in variants:
            m = re.search(r"(?<![a-z])" + re.escape(v) + r"(?![a-z])", n)
            if m:
                window = n[m.start(): m.end() + 40].split("\n")[0]
                lvl = language_level_value(window)
                labels = {1: "básico", 2: "intermediário", 3: "avançado", 4: "fluente"}
                out.append({"name": name, "level": "nativo" if name == "Português" else labels.get(lvl or 2, "intermediário")})
                break
    return out


def parse_rules(text: str) -> dict[str, Any]:
    sections = split_sections(text)
    header = sections.get("header", "")
    first_lines = [l for l in header.splitlines() if l.strip()][:6]
    full_name = None
    for l in first_lines:
        if 2 <= len(l.split()) <= 6 and not re.search(r"[@\d/:]", l) and len(l) < 60:
            full_name = l.title() if l.isupper() else l
            break
    exp_text = sections.get("experience", "") or text
    experiences, years = parse_experiences(exp_text)
    current_title = experiences[0]["title"] if experiences else None
    skills_text = "\n".join([sections.get("skills", ""), sections.get("summary", ""), exp_text, sections.get("courses", ""), sections.get("certifications", "")])
    tech = find_skills(skills_text, "tech")
    soft = find_skills(text, "soft")
    edu_text = sections.get("education", "")
    edu_level = detect_education(edu_text or text)
    education = [{"description": l} for l in edu_text.splitlines()[:6] if l.strip()]
    certifications = [l.strip(" •-*") for l in sections.get("certifications", "").splitlines() if l.strip()][:15]
    courses = [l.strip(" •-*") for l in sections.get("courses", "").splitlines() if l.strip()][:20]
    tools_set = {"Excel", "Power BI", "Tableau", "Jira", "Confluence", "Figma", "SAP", "Salesforce", "TOTVS", "Git", "Docker", "Looker", "Qlik"}
    tools = [s for s in tech if s in tools_set]
    technical = [s for s in tech if s not in tools_set]
    activities = []
    for e in experiences[:3]:
        activities.extend([a for a in (e.get("description") or "").splitlines() if 15 < len(a) < 200][:4])
    keywords = list(dict.fromkeys(technical[:8] + tools[:4]))
    return {
        "full_name": full_name,
        "current_title": current_title,
        "desired_titles": [current_title] if current_title else [],
        "summary": (sections.get("summary") or "")[:1500] or None,
        "years_experience": years,
        "seniority": detect_seniority(current_title) or seniority_from_years(years),
        "education_level": edu_level,
        "education": education,
        "courses": courses,
        "certifications": certifications,
        "experiences": experiences[:10],
        "activities": activities[:12],
        "technical_skills": technical,
        "tools": tools,
        "soft_skills": soft,
        "languages": parse_languages(sections.get("languages", "") or text),
        "suggested_keywords": keywords,
        "_known_skill_count": len(TECH_SKILLS) + len(SOFT_SKILLS),
    }


AI_SYSTEM = """Você extrai dados estruturados de currículos. Use SOMENTE o que está escrito no texto; nunca invente.
Campos ausentes devem ser null ou listas vazias. Responda apenas com JSON válido em português do Brasil."""
AI_SCHEMA = """{
 "full_name": str|null, "current_title": str|null, "desired_titles": [str], "area": str|null, "summary": str|null,
 "years_experience": número|null, "seniority": "estagio|trainee|junior|pleno|senior|especialista|lideranca|gestao"|null,
 "education_level": "medio|tecnico|superior_cursando|superior|pos_graduacao|mestrado|doutorado"|null,
 "education": [{"course": str, "institution": str|null, "end": str|null}], "courses": [str], "certifications": [str],
 "experiences": [{"title": str, "company": str|null, "start": "AAAA-MM"|null, "end": "AAAA-MM"|"atual"|null, "description": str}],
 "activities": [str], "technical_skills": [str], "tools": [str], "soft_skills": [str],
 "languages": [{"name": str, "level": "básico|intermediário|avançado|fluente|nativo"}], "suggested_keywords": [str]
}"""


def parse_with_ai(client: LLMClient, text: str) -> dict[str, Any]:
    data = client.complete_json(AI_SYSTEM, f"CURRÍCULO:\n{text[:15000]}\n\nRetorne JSON neste formato:\n{AI_SCHEMA}", max_tokens=4000)
    return data


def merge_parsed(rules: dict[str, Any], ai: dict[str, Any] | None) -> dict[str, Any]:
    if not ai:
        return rules
    merged = dict(rules)
    for k, v in ai.items():
        if v in (None, "", [], {}):
            continue
        if isinstance(v, list) and isinstance(rules.get(k), list) and k in ("technical_skills", "tools", "soft_skills", "suggested_keywords"):
            merged[k] = list(dict.fromkeys([*v, *rules[k]]))
        else:
            merged[k] = v
    return merged
