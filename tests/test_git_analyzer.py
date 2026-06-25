"""
Tests for app/services/git_analyzer.py.

We never hit the real GitHub API in tests -- `github.Github` is monkeypatched so
these run offline and deterministically. What we're verifying:

"""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.services import git_analyzer
from app.models.models import Deployment


@pytest.fixture(autouse=True)
def _reset_github_settings():
    """Ensure GITHUB_TOKEN/GITHUB_REPO don't leak between tests."""
    import app.core.config as config_mod
    original_token = config_mod.settings.GITHUB_TOKEN
    original_repo = config_mod.settings.GITHUB_REPO
    yield
    config_mod.settings.GITHUB_TOKEN = original_token
    config_mod.settings.GITHUB_REPO = original_repo


def test_no_credentials_returns_mock(db_session):
    import app.core.config as config_mod
    config_mod.settings.GITHUB_TOKEN = None
    config_mod.settings.GITHUB_REPO = None

    result = git_analyzer.get_recent_deployments(db_session, "checkout-api")

    assert len(result) == 1
    assert result[0].commit_sha == "mock1234abcd"
    assert "mock" in result[0].message.lower()


def _make_fake_commit(sha: str, author_login: str, message: str, when: datetime):
    """Builds an object shaped enough like a PyGithub Commit for our code to read."""
    commit_author = SimpleNamespace(name=author_login, date=when)
    inner_commit = SimpleNamespace(author=commit_author, message=message)
    return SimpleNamespace(
        sha=sha,
        author=SimpleNamespace(login=author_login),
        commit=inner_commit,
    )


def test_real_api_success_persists_deployments(db_session, monkeypatch):
    import app.core.config as config_mod
    config_mod.settings.GITHUB_TOKEN = "fake-token"
    config_mod.settings.GITHUB_REPO = "acme/checkout-api"

    now = datetime.now(timezone.utc)
    fake_commits = [
        _make_fake_commit("abc111", "jdoe", "Fix payment retry logic", now - timedelta(hours=1)),
        _make_fake_commit("def222", "asmith", "Bump db pool size", now - timedelta(hours=3)),
    ]

    class FakeRepo:
        def get_commits(self, since=None):
            return fake_commits

    class FakeGithub:
        def __init__(self, auth=None):
            pass

        def get_repo(self, name):
            assert name == "acme/checkout-api"
            return FakeRepo()

    monkeypatch.setattr("github.Github", FakeGithub)
    monkeypatch.setattr("github.Auth.Token", lambda token: token)

    result = git_analyzer.get_recent_deployments(db_session, "checkout-api")

    assert len(result) == 2
    shas = {d.commit_sha for d in result}
    assert shas == {"abc111", "def222"}

    # Persisted -- a fresh query should find them too.
    persisted = db_session.query(Deployment).filter(Deployment.service_name == "checkout-api").all()
    assert len(persisted) == 2


def test_cache_hit_avoids_second_api_call(db_session, monkeypatch):
    import app.core.config as config_mod
    config_mod.settings.GITHUB_TOKEN = "fake-token"
    config_mod.settings.GITHUB_REPO = "acme/checkout-api"

    call_count = {"n": 0}

    class FakeRepo:
        def get_commits(self, since=None):
            call_count["n"] += 1
            return [_make_fake_commit("abc111", "jdoe", "Fix bug", datetime.now(timezone.utc))]

    class FakeGithub:
        def __init__(self, auth=None):
            pass

        def get_repo(self, name):
            return FakeRepo()

    monkeypatch.setattr("github.Github", FakeGithub)
    monkeypatch.setattr("github.Auth.Token", lambda token: token)

    first = git_analyzer.get_recent_deployments(db_session, "checkout-api")
    second = git_analyzer.get_recent_deployments(db_session, "checkout-api")

    assert len(first) == 1
    assert len(second) == 1
    assert call_count["n"] == 1, "second call should have hit the DB cache, not the API"


def test_api_failure_falls_back_gracefully(db_session, monkeypatch):
    import app.core.config as config_mod
    config_mod.settings.GITHUB_TOKEN = "fake-token"
    config_mod.settings.GITHUB_REPO = "acme/checkout-api"

    class FakeGithub:
        def __init__(self, auth=None):
            pass

        def get_repo(self, name):
            raise RuntimeError("simulated GitHub API outage")

    monkeypatch.setattr("github.Github", FakeGithub)
    monkeypatch.setattr("github.Auth.Token", lambda token: token)

    # Must not raise -- the incident pipeline depends on this never crashing.
    result = git_analyzer.get_recent_deployments(db_session, "checkout-api")
    assert result == []
