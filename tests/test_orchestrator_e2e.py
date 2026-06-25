"""
End-to-end test of the orchestrator's full data flow: webhook -> log collection ->
git context -> AI reasoning -> action recommendation -> audit trail, using a
mocked GitHub API
"""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.models.models import Incident, RootCause, Action, ActionStatus, AuditLog


def _patch_github(monkeypatch, sha="deadbeef1234"):
    commit_author = SimpleNamespace(name="jdoe", date=datetime.now(timezone.utc) - timedelta(hours=1))
    inner_commit = SimpleNamespace(author=commit_author, message="Refactor DB connection pooling")
    fake_commit = SimpleNamespace(sha=sha, author=SimpleNamespace(login="jdoe"), commit=inner_commit)

    class FakeRepo:
        def get_commits(self, since=None):
            return [fake_commit]

    class FakeGithub:
        def __init__(self, auth=None):
            pass

        def get_repo(self, name):
            return FakeRepo()

    monkeypatch.setattr("github.Github", FakeGithub)
    monkeypatch.setattr("github.Auth.Token", lambda token: token)


def test_full_pipeline_with_github_context(client, db_session, monkeypatch):
    import app.core.config as config_mod
    config_mod.settings.GITHUB_TOKEN = "fake-token"
    config_mod.settings.GITHUB_REPO = "acme/checkout-api"
    _patch_github(monkeypatch)

    payload = {
        "labels": {"service": "checkout-api", "severity": "critical"},
        "annotations": {"summary": "checkout-api returning 500 on /pay"},
        "stack_trace": "psycopg2.OperationalError: connection refused to database orders",
        "endpoint": "/pay",
    }

    r = client.post("/webhooks/prometheus", json=payload)
    assert r.status_code == 200
    incident_id = r.json()["incident_id"]

    incident = db_session.query(Incident).filter(Incident.id == incident_id).first()
    assert incident.status.value == "awaiting_approval"
    assert incident.error_type.value == "db_connection_failure"

    root_cause = db_session.query(RootCause).filter(RootCause.incident_id == incident_id).first()
    assert root_cause is not None
    assert root_cause.contributing_commit_sha == "deadbeef1234"
    assert "deadbeef" in root_cause.hypothesis  # mock LLM cites the commit it found

    action = db_session.query(Action).filter(Action.incident_id == incident_id).first()
    assert action is not None
    assert action.status == ActionStatus.RECOMMENDED  # never auto-created as anything else
    assert action.action_type.value == "restart_container"  # db_connection_failure mapping

    audit_event_types = {
        e.event_type for e in db_session.query(AuditLog).filter(AuditLog.incident_id == incident_id).all()
    }
    expected_subset = {
        "alert.received", "logs.collected", "git_context.fetched",
        "root_cause.identified", "action.recommended", "notification.sent",
    }
    assert expected_subset.issubset(audit_event_types)


def test_full_pipeline_without_github_context_falls_back_to_mock_deploy(client, db_session, monkeypatch):
    import app.core.config as config_mod
    config_mod.settings.GITHUB_TOKEN = None
    config_mod.settings.GITHUB_REPO = None

    payload = {
        "labels": {"service": "inventory-api"},
        "annotations": {"summary": "Internal Server Error 500"},
    }

    r = client.post("/webhooks/prometheus", json=payload)
    assert r.status_code == 200
    incident_id = r.json()["incident_id"]

    root_cause = db_session.query(RootCause).filter(RootCause.incident_id == incident_id).first()
    assert root_cause.contributing_commit_sha == "mock1234abcd"
