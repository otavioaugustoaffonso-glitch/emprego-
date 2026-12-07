"""Testes da API HTTP (autenticação, perfil, currículo, vagas, candidaturas, configurações, LGPD)."""
import io

import docx
from fpdf import FPDF
from sqlalchemy import select

from app.models import IntegrationCredential
from app.services import runner as runner_mod
from tests.conftest import PROFILE
from tests.test_pipeline import BrokenConnector, FakeConnector

RESUME_LINES = [
    "JOÃO DA SILVA", "joao@example.com | (11) 99999-0000", "", "Resumo", "Analista de dados com foco em BI e automação.", "",
    "Experiência Profissional", "Analista de Dados - Empresa Alfa 03/2021 - atual", "Criação de dashboards em Power BI e rotinas em Python e SQL.",
    "Assistente de BI - Empresa Beta 01/2019 - 02/2021", "Relatórios em Excel e consultas SQL.", "",
    "Formação Acadêmica", "Bacharelado em Estatística - USP (2018)", "", "Competências", "Python, SQL, Power BI, Pandas, Git, Excel",
    "", "Idiomas", "Inglês avançado", "Espanhol básico",
]


def make_docx() -> bytes:
    d = docx.Document()
    for line in RESUME_LINES:
        d.add_paragraph(line)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def make_pdf() -> bytes:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=11)
    for line in RESUME_LINES:
        pdf.cell(0, 7, line.encode("latin-1", "replace").decode("latin-1"), new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())


def test_auth_flow(client):
    r = client.post("/api/auth/register", json={"name": "A", "email": "a@example.com", "password": "fraca", "consent": True})
    assert r.status_code == 422
    r = client.post("/api/auth/register", json={"name": "Ana", "email": "a@example.com", "password": "senha12345", "consent": False})
    assert r.status_code == 422
    r = client.post("/api/auth/register", json={"name": "Ana", "email": "a@example.com", "password": "senha12345", "consent": True})
    assert r.status_code == 200
    assert client.post("/api/auth/register", json={"name": "Ana", "email": "a@example.com", "password": "senha12345", "consent": True}).status_code == 409
    client.cookies.clear()
    assert client.get("/api/auth/me").status_code == 401
    assert client.post("/api/auth/login", json={"email": "a@example.com", "password": "errada123"}).status_code == 401
    r = client.post("/api/auth/login", json={"email": "a@example.com", "password": "senha12345"})
    assert r.status_code == 200 and "jf_session" in r.cookies
    assert client.get("/api/auth/me").json()["email"] == "a@example.com"


def test_profile_and_resume_import(auth_client):
    r = auth_client.put("/api/profile", json=PROFILE)
    assert r.status_code == 200 and r.json()["desired_titles"] == PROFILE["desired_titles"]
    for name, content in (("cv.docx", make_docx()), ("cv.pdf", make_pdf())):
        r = auth_client.post("/api/resumes", files={"file": (name, content)})
        assert r.status_code == 200, r.text
        p = r.json()["parsed"]
        assert p["full_name"].lower().startswith("jo")
        assert {"Python", "SQL", "Power BI"} <= set(p["technical_skills"] + p["tools"])
        assert p["education_level"] == "superior"
        assert p["years_experience"] and p["years_experience"] >= 5
        assert any(l["name"] == "Inglês" and l["level"] == "avançado" for l in p["languages"])
        assert p["experiences"][0]["title"].startswith("Analista de Dados")
    assert auth_client.post("/api/resumes", files={"file": ("x.txt", b"abc")}).status_code == 415
    assert len(auth_client.get("/api/resumes").json()) == 2


def test_search_jobs_filters_export_and_applications(auth_client, monkeypatch):
    monkeypatch.setattr(runner_mod, "all_connectors", lambda: [FakeConnector(), BrokenConnector()])
    auth_client.put("/api/profile", json=PROFILE)
    r = auth_client.post("/api/searches/run?wait=true", json={"titles": ["Analista de Dados"]})
    assert r.status_code == 200 and r.json()["total_new"] == 3
    jobs = auth_client.get("/api/jobs").json()
    assert jobs["total"] == 2  # a vaga excluída ("estágio") não aparece por padrão
    assert jobs["items"][0]["score"] >= jobs["items"][1]["score"]
    assert all(i["url"].startswith("https://") for i in jobs["items"])
    assert auth_client.get("/api/jobs?include_excluded=true").json()["total"] == 3
    assert auth_client.get("/api/jobs?min_score=99").json()["total"] == 0
    assert auth_client.get("/api/jobs?company=Empresa Y").json()["total"] == 1
    assert auth_client.get("/api/jobs?sort=recent").status_code == 200
    jid = jobs["items"][0]["id"]
    detail = auth_client.get(f"/api/jobs/{jid}").json()
    assert detail["breakdown"]["title"]["score"] >= 90 and detail["analysis"]["requirements"]
    assert auth_client.get("/api/jobs?only_new=true").json()["total"] == 1  # abrir marcou como vista
    cmp_ = auth_client.get(f"/api/jobs/compare?ids={jid},{jobs['items'][1]['id']}").json()
    assert len(cmp_) == 2
    csv = auth_client.get("/api/jobs/export?format=csv")
    assert csv.status_code == 200 and "Link original" in csv.content.decode("utf-8-sig")
    xlsx = auth_client.get("/api/jobs/export?format=xlsx")
    assert xlsx.content[:2] == b"PK"
    # candidaturas
    r = auth_client.put(f"/api/applications/by-job/{jid}", json={"status": "quero_candidatar", "notes": "Falar com RH"})
    app_id = r.json()["id"]
    r = auth_client.post(f"/api/applications/{app_id}/events", json={"kind": "reminder", "title": "Enviar currículo", "due_at": "2026-12-10T12:00:00Z"})
    assert r.status_code == 200 and r.json()["events"][0]["kind"] == "reminder"
    r = auth_client.put(f"/api/applications/by-job/{jid}", json={"status": "candidatura_realizada"})
    assert r.json()["applied_at"] is not None
    assert any(e["kind"] == "status" for e in r.json()["events"])
    assert auth_client.get("/api/jobs?match_status=candidatura_realizada").json()["total"] == 1
    dash = auth_client.get("/api/dashboard").json()
    assert dash["total_jobs"] == 2 and dash["last_update"] and dash["top_matches"]
    assert auth_client.get("/api/reports/weekly").json()["new_jobs"] == 2
    hist = auth_client.get("/api/searches").json()
    assert hist[0]["status"] == "partial"
    assert auth_client.get(f"/api/searches/{hist[0]['id']}").json()["queries"]


def test_credentials_are_encrypted_and_masked(auth_client, db):
    r = auth_client.put("/api/settings/integrations/serpapi", json={"values": {"api_key": "sk-super-secret-123456"}})
    assert r.status_code == 200
    row = db.scalar(select(IntegrationCredential))
    assert "sk-super-secret" not in row.encrypted_data
    items = {i["provider"]: i for i in auth_client.get("/api/settings/integrations").json()}
    assert items["serpapi"]["configured"] and "••••" in items["serpapi"]["values"]["api_key"]
    # salvar de novo o valor mascarado não sobrescreve a chave real
    auth_client.put("/api/settings/integrations/serpapi", json={"values": {"api_key": items["serpapi"]["values"]["api_key"]}})
    from app.services.credentials import get_credentials

    db.expire_all()
    assert get_credentials(db, row.user_id, "serpapi")["api_key"] == "sk-super-secret-123456"
    sources = {s["key"]: s for s in auth_client.get("/api/sources").json()}
    assert sources["site_linkedin"]["configured"] is True
    assert sources["adzuna"]["configured"] is False and sources["adzuna"]["status"] == "not_configured"
    assert sources["remotive"]["requires_credentials"] is False


def test_preferences_and_lgpd(auth_client):
    r = auth_client.put("/api/settings/preferences", json={"match_weights": {"salary": 20}, "notification_rules": {"channels": ["in_app", "telegram"], "min_score": 90},
                                                          "favorite_companies": ["Empresa X"]})
    assert r.json()["match_weights"]["salary"] == 20 and r.json()["notification_rules"]["min_score"] == 90
    export = auth_client.get("/api/privacy/export")
    assert export.status_code == 200 and b"maria@example.com" in export.content
    assert auth_client.request("DELETE", "/api/privacy/account", json={"password": "errada"}).status_code == 400
    assert auth_client.request("DELETE", "/api/privacy/account", json={"password": "senha12345"}).status_code == 200
    assert auth_client.get("/api/auth/me").status_code == 401


def test_user_isolation(client, monkeypatch):
    monkeypatch.setattr(runner_mod, "all_connectors", lambda: [FakeConnector()])
    a = client.post("/api/auth/register", json={"name": "Ana", "email": "a1@example.com", "password": "senha12345", "consent": True}).json()
    client.put("/api/profile", json=PROFILE, headers={"Authorization": f"Bearer {a['access_token']}"})
    client.post("/api/searches/run?wait=true", json={"titles": ["Analista de Dados"]}, headers={"Authorization": f"Bearer {a['access_token']}"})
    jid = client.get("/api/jobs", headers={"Authorization": f"Bearer {a['access_token']}"}).json()["items"][0]["id"]
    client.cookies.clear()
    b = client.post("/api/auth/register", json={"name": "Bia", "email": "b1@example.com", "password": "senha12345", "consent": True}).json()
    client.cookies.clear()
    hb = {"Authorization": f"Bearer {b['access_token']}"}
    assert client.get(f"/api/jobs/{jid}", headers=hb).status_code == 404
    assert client.get("/api/jobs", headers=hb).json()["total"] == 0


def test_manual_search_without_terms_uses_profile_titles(auth_client, monkeypatch):
    monkeypatch.setattr(runner_mod, "all_connectors", lambda: [FakeConnector()])
    # perfil sem cargos -> pede um termo
    r = auth_client.post("/api/searches/run?wait=true", json={})
    assert r.status_code == 422
    auth_client.put("/api/profile", json=PROFILE)
    r = auth_client.post("/api/searches/run?wait=true", json={})
    assert r.status_code == 200, r.text
    assert r.json()["status"] in ("success", "partial")
