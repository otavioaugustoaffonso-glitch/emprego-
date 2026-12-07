import re
from collections.abc import Iterator

import psycopg
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.core.config import settings


class Base(DeclarativeBase):
    pass


_SUPABASE_POOLER = re.compile(r"aws-(\d)-([a-z0-9-]+)\.pooler\.supabase\.com")


def candidate_urls(url: str) -> list[str]:
    """O pooler do Supabase fica em aws-0-<região> ou aws-1-<região>, conforme o projeto.

    Se a URL aponta para um deles e o projeto estiver no outro, tentamos as alternativas.
    """
    m = _SUPABASE_POOLER.search(url)
    if not m:
        return [url]
    alts = [url.replace(m.group(0), f"aws-{i}-{m.group(2)}.pooler.supabase.com") for i in range(3) if str(i) != m.group(1)]
    return [url, *alts]


_working: list[str] = []


def _connect(serverless: bool):
    libpq = settings.database_url.replace("postgresql+psycopg://", "postgresql://", 1)
    kwargs = {"prepare_threshold": None} if serverless else {}
    urls = _working or candidate_urls(libpq)
    last: Exception | None = None
    for u in urls:
        try:
            conn = psycopg.connect(u, connect_timeout=10, **kwargs)
            if not _working:
                _working.append(u)
            return conn
        except psycopg.OperationalError as exc:
            msg = str(exc)
            last = exc
            # só tenta o próximo host quando o erro indica host/tenant errado
            if not any(s in msg for s in ("Tenant or user not found", "resolve host", "Name or service not known")):
                raise
    raise last  # type: ignore[misc]


if settings.vercel or settings.task_mode == "inline":
    # Serverless: sem pool (cada invocação abre e fecha) e sem prepared statements, o que é
    # exigido pelo pooler em modo transação do Supabase (porta 6543).
    engine = create_engine("postgresql+psycopg://", creator=lambda: _connect(True), poolclass=NullPool, future=True)
else:
    # Pool pequeno: compatível com o limite de conexões do pooler gratuito do Supabase.
    engine = create_engine("postgresql+psycopg://", creator=lambda: _connect(False), pool_pre_ping=True, pool_size=5,
                           max_overflow=5, pool_recycle=300, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
