"""Testes com as APIs REAIS (rede). Execute com: RUN_LIVE=1 pytest tests/test_live_sources.py -v

Verificam que cada fonte gratuita responde e que os campos essenciais (título, link) vêm preenchidos.
"""
import os

import pytest

from app.services.sources.ats import GreenhouseConnector, LeverConnector
from app.services.sources.base import QueryPlan, SourceContext
from app.services.sources.remote_boards import ArbeitnowConnector, RemoteOKConnector, RemotiveConnector, WeWorkRemotelyConnector

pytestmark = pytest.mark.skipif(os.environ.get("RUN_LIVE") != "1", reason="defina RUN_LIVE=1 para testar fontes reais")
PLAN = QueryPlan(titles=["Software Engineer"], keywords=[], locations=[], max_queries=1, remote_only=False, international=True)


@pytest.mark.parametrize("conn,config", [
    (RemotiveConnector(), {}),
    (RemoteOKConnector(), {}),
    (WeWorkRemotelyConnector(), {"feeds": ["programming"]}),
    (ArbeitnowConnector(), {}),
    (GreenhouseConnector(), {"companies": ["gitlab"], "use_defaults": False}),
    (LeverConnector(), {"companies": ["spotify"], "use_defaults": False}),
])
def test_live_source(conn, config):
    ctx = SourceContext(user_id=None, config=config)
    spec = conn.build_queries(PLAN, ctx)[0]
    jobs = conn.search(spec, ctx)
    print(f"{conn.name}: {len(jobs)} vagas para '{spec.label()}'")
    for j in jobs[:3]:
        assert j.title and j.url.startswith("http")
        assert j.source_key == conn.key
