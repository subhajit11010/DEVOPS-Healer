"""
Shared pytest fixtures.

"""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.session import Base, get_db
from app.models import models  # noqa: F401 -- registers models on Base.metadata


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def client(db_session):
    """TestClient with the app's DB dependency overridden to use db_session's engine,
    and AUTOMATION_ENABLED/USE_CELERY forced to known values so tests are deterministic
    regardless of the host environment's .env."""
    from fastapi.testclient import TestClient
    from app.main import app
    import app.core.config as config_mod

    config_mod.settings.AUTOMATION_ENABLED = False
    config_mod.settings.USE_CELERY = False

    def _override_get_db():
        try:
            yield db_session
        finally:
            pass  # db_session fixture owns close/dispose

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
