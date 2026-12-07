from app.services.matching.engine import compute_match
from tests.conftest import PROFILE
from tests.test_normalize_and_parsing import DESCRIPTION


def job(**kw):
    base = {"title": "Analista de Dados Pleno", "company_name": "Empresa X", "description": DESCRIPTION, "location": "São Paulo, SP",
            "city": "São Paulo", "state": "SP", "country": "Brasil", "work_mode": "hybrid", "contract_type": "clt",
            "salary_min": 8000, "salary_max": 11000, "salary_currency": "BRL", "salary_period": "month", "data_quality": "full", "status": "active"}
    base.update(kw)
    return base


def test_good_match_is_high_and_transparent():
    r = compute_match(PROFILE, job())
    assert r.score >= 75, r.breakdown
    assert r.breakdown["title"]["score"] >= 95
    assert r.breakdown["salary"]["score"] == 100
    assert r.breakdown["location"]["score"] == 100
    assert r.breakdown["experience"]["score"] == 100
    # Airflow e AWS são desejáveis: aparecem como faltantes "desejável", não obrigatórias
    types = {m["skill"]: m["type"] for m in r.missing_skills}
    assert types.get("Airflow") == "desejável" and types.get("AWS") == "desejável"
    statuses = {i["status"] for i in r.requirements}
    assert "met" in statuses
    assert r.explanation and "%" in r.explanation
    assert r.confidence == "alta"


def test_desirable_missing_penalizes_less_than_required_missing():
    only_desirable_missing = compute_match(PROFILE, job())
    profile_missing_required = {**PROFILE, "technical_skills": ["Pandas"], "tools": []}
    required_missing = compute_match(profile_missing_required, job())
    assert required_missing.breakdown["technical"]["score"] < only_desirable_missing.breakdown["technical"]["score"]
    assert any("obrigatórias" in d for d in required_missing.difficulties)


def test_unrelated_title_caps_score():
    r = compute_match(PROFILE, job(title="Motorista de Caminhão", description="Requisitos: CNH categoria E"))
    assert r.score <= 50


def test_excluded_keyword_and_blocked_company():
    r = compute_match(PROFILE, job(title="Estágio em Análise de Dados"))
    assert r.excluded and r.score == 0
    r2 = compute_match({**PROFILE, "blocked_companies": ["Empresa X"]}, job())
    assert r2.excluded


def test_missing_information_is_not_evaluated_not_invented():
    r = compute_match(PROFILE, job(salary_min=None, salary_max=None, work_mode=None, description=None, data_quality="partial"))
    assert r.breakdown["salary"]["score"] is None
    assert r.breakdown["modality"]["score"] is None
    assert r.confidence in ("baixa", "média")


def test_weights_are_configurable():
    j = job(salary_max=5000, salary_min=4000)
    low_salary_weight = compute_match(PROFILE, j, {"salary": 0})
    high_salary_weight = compute_match(PROFILE, j, {"salary": 80})
    assert high_salary_weight.score < low_salary_weight.score


def test_remote_restricted_region():
    r = compute_match(PROFILE, job(work_mode="remote", location="USA Only", city=None, state=None, country=None))
    assert r.breakdown["location"]["score"] == 30
