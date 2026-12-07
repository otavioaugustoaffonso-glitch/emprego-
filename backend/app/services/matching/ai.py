"""Camada de IA do matching híbrido (opcional).

A IA recebe o perfil, a vaga e a análise por regras, e devolve uma avaliação
estruturada. Nota final = 60% regras + 40% IA (ambas exibidas ao usuário).
"""
from __future__ import annotations

import json
from typing import Any

from app.services.llm.client import LLMClient, LLMError
from app.services.matching.engine import MatchResult

SYSTEM = """Você é um recrutador técnico sênior que avalia a compatibilidade entre um candidato e uma vaga.
Regras obrigatórias:
- Use SOMENTE as informações fornecidas. Nunca invente requisitos, salários, datas ou fatos.
- Separe requisitos OBRIGATÓRIOS de DESEJÁVEIS (diferenciais). Requisitos desejáveis não atendidos pesam pouco.
- Se a descrição da vaga for incompleta, diga isso e seja conservador na nota.
- Responda em português do Brasil, SOMENTE com um objeto JSON válido, sem texto fora dele."""

SCHEMA = """{
  "score": inteiro 0-100,
  "dimension_scores": {"title": 0-100, "technical": 0-100, "experience": 0-100 ou null, "seniority": 0-100 ou null},
  "requirements": [{"text": "requisito", "type": "obrigatório|desejável", "status": "met|partial|unmet|unknown", "evidence": "por quê"}],
  "positives": ["pontos positivos"],
  "difficulties": ["possíveis dificuldades para a candidatura"],
  "missing_skills": ["competências que faltam"],
  "resume_keywords": ["palavras-chave para destacar no currículo"],
  "explanation": "3 a 5 frases explicando por que a vaga combina (ou não) com o perfil"
}"""


def profile_summary(p: dict[str, Any]) -> dict[str, Any]:
    keys = ["current_title", "desired_titles", "area", "seniority", "years_experience", "education_level", "education",
            "certifications", "technical_skills", "tools", "soft_skills", "languages", "experiences", "activities",
            "work_modes", "city", "state", "country", "salary_min", "salary_ideal", "salary_currency", "contract_types"]
    out = {k: p.get(k) for k in keys if p.get(k)}
    if out.get("experiences"):
        out["experiences"] = out["experiences"][:6]
    return out


def ai_evaluate(client: LLMClient, profile: dict[str, Any], job: dict[str, Any], rules: MatchResult) -> dict[str, Any]:
    job_payload = {
        "title": job.get("title"), "company": job.get("company_name"), "location": job.get("location"),
        "work_mode": job.get("work_mode"), "salary": job.get("salary_text"), "contract": job.get("contract_type"),
        "description": (job.get("description") or "")[:7000], "data_quality": job.get("data_quality"),
    }
    user = (
        f"PERFIL DO CANDIDATO:\n{json.dumps(profile_summary(profile), ensure_ascii=False)}\n\n"
        f"VAGA:\n{json.dumps(job_payload, ensure_ascii=False)}\n\n"
        f"ANÁLISE PRÉVIA POR REGRAS (nota {rules.score}%):\n"
        f"{json.dumps({k: v['score'] for k, v in rules.breakdown.items()}, ensure_ascii=False)}\n\n"
        f"Devolva JSON exatamente neste formato:\n{SCHEMA}"
    )
    data = client.complete_json(SYSTEM, user, max_tokens=2500)
    try:
        data["score"] = max(0, min(100, int(data.get("score"))))
    except (TypeError, ValueError) as exc:
        raise LLMError("Resposta da IA sem nota válida") from exc
    return data


def combine(rules: MatchResult, ai: dict[str, Any] | None) -> tuple[int, str, dict[str, Any]]:
    """Retorna (nota final, explicação, análise mesclada)."""
    analysis = rules.analysis()
    if not ai:
        return rules.score, rules.explanation, analysis
    final = 0 if rules.excluded else int(round(0.6 * rules.score + 0.4 * ai["score"]))
    analysis["ai"] = {
        "score": ai["score"], "dimension_scores": ai.get("dimension_scores"), "requirements": ai.get("requirements") or [],
        "positives": ai.get("positives") or [], "difficulties": ai.get("difficulties") or [],
        "missing_skills": ai.get("missing_skills") or [], "resume_keywords": ai.get("resume_keywords") or [],
    }
    explanation = (ai.get("explanation") or "").strip() or rules.explanation
    return final, explanation, analysis
