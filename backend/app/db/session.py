from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings


class Base(DeclarativeBase):
    pass


if settings.vercel or settings.task_mode == "inline":
    # Serverless: sem pool (cada invocação abre e fecha) e sem prepared statements, o que é
    # exigido pelo pooler em modo transação do Supabase (porta 6543).
    engine = create_engine(settings.database_url, poolclass=NullPool, connect_args={"prepare_threshold": None}, future=True)
else:
    # Pool pequeno: compatível com o limite de conexões do pooler gratuito do Supabase.
    engine = create_engine(settings.database_url, pool_pre_ping=True, pool_size=5, max_overflow=5, pool_recycle=300, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
