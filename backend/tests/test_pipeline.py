"""Testes de integração com PostgreSQL: deduplicação, pipeline de busca, notificações e agendamento."""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select

from app.core.security import hash_password
from app.models import Job, JobMatch, Notification, ProfessionalProfile, SearchHistory, SearchProfile, User, UserPreferences
from app.services import runner as runner_mod
from app.services.ingest import upsert_job
from app.services.notifier import notify_matches
from app.services.scheduler import claim_due_profiles, compute_next_run
from app.services.sources.base import JobSourceConnector, QueryPlan, QuerySpec, RawJob, SourceContext, SourceError
from tests.conftest import PROFILE
from tests.test_normalize_and_parsing import DESCRIPTION


def raw(**kw) -> RawJob:
    base = dict(source_key="fake", source_name="Fake", external_id="1", title="Analista de Dados Pleno", url="https://example.com/jobs/1",
                company="Empresa X", description=DESCRIPTION, location="São Paulo, SP", work_mode="hybrid")
    base.update(kw)
    return RawJob(**base)


def make_user(db, **profile) -> User:
    u = User(email="u@example.com", name="U", password_hash=hash_password("senha12345"))
    db.add(u)
    db.flush()
    db.add(UserPreferences(user_id=u.id, match_weights={}, notification_rules={"channels": ["in_app"], "min_score": 70}, favorite_companies=[],
                           blocked_companies=[]))
    db.add(ProfessionalProfile(user_id=u.id, **{**PROFILE, **profile}))
    db.commit()
    return u


def test_dedup_same_source_canonical_url_and_cross_source(db):
    j1, s1 = upsert_job(db, raw())
    assert s1 == "new"
    j2, s2 = upsert_job(db, raw())  # mesma fonte/id
    assert s2 == "seen" and j2.id == j1.id
    j3, s3 = upsert_job(db, raw(source_key="other", external_id="zz", url="https://example.com/jobs/1?utm_source=google"))
    assert s3 == "duplicate" and j3.id == j1.id  # mesma URL canônica
    j4, s4 = upsert_job(db, raw(source_key="site_linkedin", external_id="li", url="https://www.linkedin.com/jobs/view/4000000001",
                                title="Analista de Dados Pleno (Remoto)", company="EMPRESA X LTDA", description=None, data_quality="partial"))
    assert s4 == "duplicate" and j4.id == j1.id  # mesmo título+empresa+cidade
    assert j1.raw["also_found_in"][0]["source"] == "Fake" or j1.raw["also_found_in"]
    db.commit()
    assert db.scalar(select(func.count(Job.id))) == 1


def test_republished_job_detected(db):
    j1, _ = upsert_job(db, raw())
    j1.status = "expired"
    db.commit()
    j2, state = upsert_job(db, raw(source_key="fake", external_id="2", url="https://example.com/jobs/2"))
    assert state == "republished"
    assert j2.is_republished and j2.duplicate_of_id == j1.id


def test_invalid_jobs_rejected(db):
    assert upsert_job(db, raw(url="javascript:alert(1)"))[1] == "invalid"
    assert upsert_job(db, raw(title=""))[1] == "invalid"


def test_missing_fields_stay_null(db):
    job, _ = upsert_job(db, raw(description=None, location=None, work_mode=None, company=None))
    assert job.salary_min is None and job.posted_at is None and job.company_name is None and job.location is None


class FakeConnector(JobSourceConnector):
    key = "fake"
    name = "Fake"
    calls = 0

    def build_queries(self, plan: QueryPlan, ctx: SourceContext):
        return [QuerySpec(text=t) for t in plan.titles]

    def search(self, spec, ctx):
        FakeConnector.calls += 1
        return [
            raw(external_id="a", url="https://example.com/a"),
            raw(external_id="b", url="https://example.com/b", title="Cientista de Dados", company="Empresa Y"),
            raw(external_id="c", url="https://example.com/c", title="Estágio em Dados", company="Empresa Z"),
        ]


class BrokenConnector(JobSourceConnector):
    key = "broken"
    name = "Broken"

    def build_queries(self, plan, ctx):
        return [QuerySpec(text="x")]

    def search(self, spec, ctx):
        raise SourceError("fonte fora do ar")


@pytest.fixture
def fake_sources(monkeypatch):
    monkeypatch.setattr(runner_mod, "all_connectors", lambda: [FakeConnector(), BrokenConnector()])
    FakeConnector.calls = 0


def test_full_search_pipeline(db, fake_sources):
    user = make_user(db)
    h = runner_mod.run_search(db, user.id, None, overrides={"titles": ["Analista de Dados"]})
    assert h.status == "partial"  # uma fonte falhou, a outra funcionou
    assert any(e["source"] == "broken" for e in h.errors)
    assert h.total_new == 3
    matches = db.scalars(select(JobMatch).where(JobMatch.user_id == user.id)).all()
    assert len(matches) == 3
    excluded = [m for m in matches if m.excluded]
    assert len(excluded) == 1  # "estágio" é palavra excluída
    best = max(matches, key=lambda m: m.score)
    assert best.score >= 70 and best.breakdown["title"]["score"] >= 95
    # notificações in-app só para vagas acima do limite, sem a excluída
    notes = db.scalars(select(Notification).where(Notification.user_id == user.id)).all()
    assert notes and all(n.channel == "in_app" for n in notes)
    # segunda execução: nada novo, sem notificações repetidas
    n_before = len(notes)
    h2 = runner_mod.run_search(db, user.id, None, overrides={"titles": ["Analista de Dados"]})
    assert h2.total_new == 0
    assert db.scalar(select(func.count(Notification.id))) == n_before
    assert db.scalar(select(func.count(SearchHistory.id))) == 2


def test_notifications_never_repeat(db, fake_sources):
    user = make_user(db)
    runner_mod.run_search(db, user.id, None, overrides={"titles": ["Analista de Dados"]}, notify=False)
    ids = [m.id for m in db.scalars(select(JobMatch)).all()]
    first = notify_matches(db, user.id, ids)
    second = notify_matches(db, user.id, ids)
    assert first["in_app"] >= 1 and second["in_app"] == 0


def test_search_without_profile_titles_fails_gracefully(db, fake_sources):
    user = make_user(db, desired_titles=[], current_title=None, keywords_required=[])
    h = runner_mod.run_search(db, user.id, None)
    assert h.status == "failed" and "cargo" in h.errors[0]["message"]


def test_scheduler_intervals_and_times(db):
    user = make_user(db)
    sp = SearchProfile(user_id=user.id, name="x", schedule_type="interval", interval_minutes=30, titles=[], keywords=[], locations=[],
                       companies=[], source_keys=[], schedule_times=[])
    now = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)
    sp.last_run_at = now
    assert compute_next_run(sp, now) == now + timedelta(minutes=30)
    sp.schedule_type, sp.schedule_times = "times", ["08:00", "18:00"]
    nxt = compute_next_run(sp, now, "America/Sao_Paulo")  # 12:00 UTC = 09:00 BRT -> próximo 18:00 BRT = 21:00 UTC
    assert nxt == datetime(2026, 12, 7, 21, 0, tzinfo=timezone.utc)
    sp.schedule_type = "manual"
    assert compute_next_run(sp, now) is None
    # claim: perfil vencido é reservado uma única vez
    sp.schedule_type, sp.interval_minutes, sp.next_run_at = "interval", 60, datetime.now(timezone.utc) - timedelta(minutes=1)
    db.add(sp)
    db.commit()
    assert claim_due_profiles(db) == [sp.id]
    assert claim_due_profiles(db) == []
