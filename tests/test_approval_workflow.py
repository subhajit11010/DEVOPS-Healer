"""
Tests for the Approval Workflow safety invariant (Module 6)
"""
import pytest

from app.models.models import Action, ActionType, ActionStatus, Incident, IncidentStatus
from app.services import action_engine
from app.services.action_engine import ActionNotApprovedError


def _make_incident_with_action(db_session, status=ActionStatus.RECOMMENDED):
    incident = Incident(service_name="checkout-api", status=IncidentStatus.AWAITING_APPROVAL)
    db_session.add(incident)
    db_session.commit()
    db_session.refresh(incident)

    action = Action(
        incident_id=incident.id,
        action_type=ActionType.RESTART_CONTAINER,
        target_service="checkout-api",
        status=status,
        rationale="test action",
    )
    db_session.add(action)
    db_session.commit()
    db_session.refresh(action)
    return incident, action


def test_action_engine_refuses_unapproved_action(db_session):
    _, action = _make_incident_with_action(db_session, status=ActionStatus.RECOMMENDED)

    with pytest.raises(ActionNotApprovedError):
        action_engine.execute_action(db_session, action)


def test_action_engine_refuses_rejected_action(db_session):
    _, action = _make_incident_with_action(db_session, status=ActionStatus.REJECTED)

    with pytest.raises(ActionNotApprovedError):
        action_engine.execute_action(db_session, action)


def test_action_engine_refuses_approved_action_when_automation_disabled(db_session):
    import app.core.config as config_mod
    config_mod.settings.AUTOMATION_ENABLED = False

    _, action = _make_incident_with_action(db_session, status=ActionStatus.APPROVED)

    with pytest.raises(ActionNotApprovedError):
        action_engine.execute_action(db_session, action)


def test_action_engine_executes_approved_action_when_automation_enabled(db_session):
    import app.core.config as config_mod
    config_mod.settings.AUTOMATION_ENABLED = True
    try:
        _, action = _make_incident_with_action(db_session, status=ActionStatus.APPROVED)

        result = action_engine.execute_action(db_session, action)

        assert result.status == ActionStatus.SUCCEEDED
        assert result.result["status"] == "simulated"
    finally:
        config_mod.settings.AUTOMATION_ENABLED = False


def test_api_rejects_approving_an_already_approved_action(client, db_session):
    _, action = _make_incident_with_action(db_session, status=ActionStatus.APPROVED)

    r = client.post(f"/actions/{action.id}/approve", json={"approved_by": "someone@example.com"})

    assert r.status_code == 409


def test_api_rejects_approving_a_rejected_action(client, db_session):
    _, action = _make_incident_with_action(db_session, status=ActionStatus.REJECTED)

    r = client.post(f"/actions/{action.id}/approve", json={"approved_by": "someone@example.com"})

    assert r.status_code == 409


def test_api_approve_requires_approver_identity(client, db_session):
    _, action = _make_incident_with_action(db_session, status=ActionStatus.RECOMMENDED)

    r = client.post(f"/actions/{action.id}/approve", json={"approved_by": ""})

    assert r.status_code == 422  # min_length=1 on ActionApproveIn.approved_by


def test_api_approve_happy_path_creates_audit_log(client, db_session):
    from app.models.models import AuditLog

    _, action = _make_incident_with_action(db_session, status=ActionStatus.RECOMMENDED)

    r = client.post(f"/actions/{action.id}/approve", json={"approved_by": "subhajit@example.com"})

    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "approved"
    assert body["approved_by"] == "subhajit@example.com"

    audit_entries = db_session.query(AuditLog).filter(AuditLog.event_type == "action.approved").all()
    assert len(audit_entries) == 1
    assert audit_entries[0].actor == "subhajit@example.com"
