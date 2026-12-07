from app.core.config import settings
from app.services import runner as runner_mod
from tests.conftest import PROFILE
from tests.test_pipeline import FakeConnector


def test_cron_requires_secret_and_runs_due_profiles(auth_client, db, monkeypatch):
    monkeypatch.setattr(runner_mod, "all_connectors", lambda: [FakeConnector()])
    monkeypatch.setattr(settings, "cron_secret", "s3cr3t-value")
    auth_client.put("/api/profile", json=PROFILE)
    assert auth_client.post("/api/cron/searches").status_code == 401
    assert auth_client.post("/api/cron/searches", headers={"Authorization": "Bearer errado"}).status_code == 401

    from datetime import datetime, timedelta, timezone

    from app.models import SearchProfile

    sp = db.query(SearchProfile).first()
    sp.next_run_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.commit()
    r = auth_client.post("/api/cron/searches", headers={"Authorization": "Bearer s3cr3t-value"})
    assert r.status_code == 200, r.text
    assert len(r.json()["ran"]) == 1 and r.json()["ran"][0]["status"] in ("success", "partial")
    # já reservado: nova chamada não repete
    r = auth_client.post("/api/cron/searches", headers={"Authorization": "Bearer s3cr3t-value"})
    assert r.json()["ran"] == []
    for t in ("reminders", "links", "weekly"):
        assert auth_client.post(f"/api/cron/{t}", headers={"Authorization": "Bearer s3cr3t-value"}).status_code == 200


def test_inline_dispatch_runs_search_in_request(auth_client, monkeypatch):
    monkeypatch.setattr(runner_mod, "all_connectors", lambda: [FakeConnector()])
    monkeypatch.setattr(settings, "task_mode", "inline")
    auth_client.put("/api/profile", json=PROFILE)
    r = auth_client.post("/api/searches/run", json={"titles": ["Analista de Dados"]})
    assert r.json() == {"queued": True, "mode": "inline"}
    runs = auth_client.get("/api/searches").json()
    assert runs and runs[0]["status"] in ("success", "partial")
