import os

os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://jobfinder:jobfinder@localhost:5432/jobfinder_test")
os.environ["TASK_MODE"] = "embedded"
os.environ["SECRET_KEY"] = "test-secret-key-0123456789-abcdefghijklmnop"
os.environ["REDIS_URL"] = "redis://localhost:6399/0"  # inexistente: força cache em memória nos testes

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db.session import Base, SessionLocal, engine  # noqa: E402
import app.models  # noqa: E402,F401


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    from app.services.sources.base import cache

    cache.clear()
    from app.api.deps import login_limiter, search_limiter

    login_limiter.calls.clear()
    search_limiter.calls.clear()
    yield


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


@pytest.fixture
def client():
    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture
def auth_client(client):
    r = client.post("/api/auth/register", json={"name": "Maria Teste", "email": "maria@example.com", "password": "senha12345", "consent": True})
    assert r.status_code == 200, r.text
    client.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return client


PROFILE = {
    "current_title": "Analista de Dados",
    "desired_titles": ["Analista de Dados", "Cientista de Dados"],
    "years_experience": 4,
    "seniority": "pleno",
    "education_level": "superior",
    "technical_skills": ["Python", "SQL", "Power BI", "Pandas", "Estatística"],
    "tools": ["Excel", "Git"],
    "soft_skills": ["Comunicação"],
    "languages": [{"name": "Inglês", "level": "intermediário"}],
    "work_modes": ["remote", "hybrid"],
    "city": "São Paulo",
    "state": "SP",
    "country": "Brasil",
    "salary_min": 7000,
    "salary_ideal": 10000,
    "contract_types": ["clt"],
    "keywords_excluded": ["estágio"],
}
