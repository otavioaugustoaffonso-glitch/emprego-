import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select

from app.api.routes import applications, auth, cron, jobs, misc, profile, searches, settings as settings_routes, sources
from app.core.config import settings
from app.core.logging import setup_logging
from app.db.session import SessionLocal
from app.models import JobSource

setup_logging()
log = logging.getLogger("jobfinder")


def sync_source_catalog() -> None:
    """Mantém a tabela job_sources alinhada ao registro de conectores."""
    from app.services.sources.registry import all_connectors

    with SessionLocal() as db:
        existing = {s.key: s for s in db.scalars(select(JobSource)).all()}
        for conn in all_connectors():
            meta = conn.metadata()
            row = existing.get(conn.key) or JobSource(key=conn.key)
            for k, v in meta.items():
                if k != "key":
                    setattr(row, k, v)
            db.add(row)
        db.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        sync_source_catalog()
    except Exception:
        log.exception("Não foi possível sincronizar o catálogo de fontes (banco migrado?)")
    if settings.task_mode == "embedded":
        from app.worker import embedded

        embedded.start()
    yield
    if settings.task_mode == "embedded":
        from app.worker import embedded

        embedded.stop()


app = FastAPI(title="JobFinder AI API", version="1.0.0", lifespan=lifespan,
              docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list, allow_credentials=True,
                   allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type"])


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    return response


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.exception("Erro não tratado em %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Erro interno. Consulte os logs do servidor."})


for r in (auth.router, profile.router, searches.router, jobs.router, applications.router, sources.router, settings_routes.router, misc.router, cron.router):
    app.include_router(r)
