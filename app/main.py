from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.db.session import Base, engine
from app.models import models  # noqa: F401 -- ensures models are registered before create_all
from app.api import webhooks, incidents, actions, reports

app = FastAPI(
    title=settings.APP_NAME,
    description="AI-powered DevOps agent: monitors alerts, analyzes logs and recent "
                 "deployments, identifies root causes, and recommends safe recovery "
                 "actions pending human approval.",
    version="0.1.0",
)

# Dashboard runs on a different origin/port (Vite dev server, default 5173) than the
# API (default 8000), so the browser needs explicit CORS permission to call it.
# Tighten allow_origins to your actual dashboard URL(s) before deploying for real.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(webhooks.router)
app.include_router(incidents.router)
app.include_router(actions.router)
app.include_router(reports.router)


@app.on_event("startup")
def on_startup():
    # Convenience for local/dev with the SQLite fallback (no docker compose / no
    # Postgres running) so `uvicorn app.main:app --reload` works immediately.
    # For Postgres (or any real deployment), this is skipped on purpose -- run
    # `alembic upgrade head` instead, which is the actual source of truth for
    # the schema (see alembic/versions/).
    if settings.DATABASE_URL.startswith("sqlite"):
        Base.metadata.create_all(bind=engine)


@app.get("/health")
def health():
    return {"status": "ok", "automation_enabled": settings.AUTOMATION_ENABLED}
