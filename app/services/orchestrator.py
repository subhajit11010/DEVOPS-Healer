"""
Orchestrator: implements the exact Data Flow section
"""
from sqlalchemy.orm import Session

from app.models import models
from app.schemas.schemas import AlertIn, AlertOut
from app.services import log_analyzer, git_analyzer, notifier
from app.services.audit import log_event
from app.services.agents.root_cause_graph import run_root_cause_analysis, AgentState


def ingest_alert(db: Session, alert_in: AlertIn) -> AlertOut:
    """Steps 1-2: durably persist the raw alert and an open Incident shell, and
    return immediately. Fast, no external calls (no LLM, no GitHub, no Slack) --
    safe to run inline in any webhook handler regardless of whether async
    processing is enabled."""
    alert = models.Alert(
        source=alert_in.source,
        service_name=alert_in.service_name,
        raw_payload=alert_in.raw_payload,
    )
    db.add(alert)
    db.commit()
    db.refresh(alert)

    incident = models.Incident(
        service_name=alert_in.service_name,
        status=models.IncidentStatus.ANALYZING,
    )
    db.add(incident)
    db.commit()
    db.refresh(incident)

    alert.incident_id = incident.id
    db.commit()
    db.refresh(alert)

    log_event(db, incident_id=incident.id, actor="system", event_type="alert.received",
              details={"source": alert_in.source.value, "service_name": alert_in.service_name})

    return AlertOut.model_validate(alert)


def process_alert(db: Session, alert: models.Alert) -> None:
    """Steps 3-9: log collection, git context, AI reasoning, action recommendation,
    notification, audit -- the part that's worth running off the request thread.

    Note on idempotency: if a Celery worker crashes after partially processing an
    alert and the task is redelivered (task_acks_late=True), this will re-run and
    create a second LogEntry/RootCause/Action for the same alert. That's acceptable
    for an MVP and fully visible in the audit trail, but tightening this to be
    strictly idempotent (e.g. a processing-state column checked at the top of this
    function) is a good next hardening step once retries are observed in practice.
    """
    incident = alert.incident
    incident_id = incident.id
    service_name = alert.service_name

    # Step 3: Log Collection Layer (Module 2)
    log_entry = log_analyzer.collect_logs(db, alert, incident_id)
    log_event(db, incident_id=incident_id, actor="system", event_type="logs.collected",
              details={"log_id": log_entry.id})

    # Git Analysis Layer (Module 4) -- fetched before reasoning so the AI Reasoning
    # Layer can correlate the error with recent deploys, per the brief's component list.
    recent_deployments = git_analyzer.get_recent_deployments(db, service_name, lookback_hours=96)
    log_event(db, incident_id=incident_id, actor="system", event_type="git_context.fetched",
              details={"deployments_found": len(recent_deployments)})

    # Step 4-5: AI Reasoning Layer (Module 3, LangGraph)
    initial_state: AgentState = {
        "service_name": service_name,
        "error_message": log_entry.error_message or "",
        "stack_trace": log_entry.stack_trace,
        "affected_endpoint": log_entry.affected_endpoint,
        "recent_deployments": [
            {"commit_sha": d.commit_sha, "author": d.author, "message": d.message,
             "deployed_at": d.deployed_at.isoformat() if d.deployed_at else None}
            for d in recent_deployments
        ],
    }
    final_state = run_root_cause_analysis(initial_state)

    incident.error_type = models.ErrorType(final_state.get("error_type", models.ErrorType.UNKNOWN.value))
    incident.summary = final_state.get("hypothesis")
    incident.status = models.IncidentStatus.AWAITING_APPROVAL
    db.commit()

    root_cause = models.RootCause(
        incident_id=incident_id,
        hypothesis=final_state.get("hypothesis", ""),
        confidence=final_state.get("confidence", 0),
        contributing_commit_sha=final_state.get("contributing_commit_sha"),
        reasoning_trace=final_state.get("trace", []),
    )
    db.add(root_cause)
    db.commit()
    db.refresh(root_cause)

    log_event(db, incident_id=incident_id, actor="ai-agent", event_type="root_cause.identified",
              details={"hypothesis": root_cause.hypothesis, "confidence": root_cause.confidence})

    # Step 6: Action Layer creates a RECOMMENDATION ONLY (Module 5+6 safety constraint)
    action = models.Action(
        incident_id=incident_id,
        action_type=models.ActionType(final_state.get("recommended_action_type")),
        target_service=service_name,
        status=models.ActionStatus.RECOMMENDED,  # never created as anything else
        rationale=final_state.get("action_rationale"),
        requested_by_ai=True,
    )
    db.add(action)
    db.commit()
    db.refresh(action)

    log_event(db, incident_id=incident_id, actor="ai-agent", event_type="action.recommended",
              details={"action_id": action.id, "action_type": action.action_type.value})

    # Step 8: Notification Layer
    notifier.notify_new_recommendation(
        service_name=service_name,
        incident_id=incident_id,
        hypothesis=root_cause.hypothesis,
        action_type=action.action_type.value,
    )
    log_event(db, incident_id=incident_id, actor="system", event_type="notification.sent", details={})


def process_incident(db: Session, incident_id: str) -> None:
    """Convenience wrapper keyed by incident_id (rather than alert_id) since that's
    what ingest_alert() returns to the webhook caller and what gets queued. Looks up
    the incident's alert and delegates to process_alert()."""
    incident = db.query(models.Incident).filter(models.Incident.id == incident_id).first()
    if not incident:
        raise ValueError(f"Incident {incident_id} not found")
    alert = (
        db.query(models.Alert)
        .filter(models.Alert.incident_id == incident_id)
        .order_by(models.Alert.received_at.asc())
        .first()
    )
    if not alert:
        raise ValueError(f"No alert found for incident {incident_id}")
    process_alert(db, alert)


def handle_incoming_alert(db: Session, alert_in: AlertIn) -> AlertOut:
    """Convenience wrapper used when ASYNC_PROCESSING is disabled / for tests:
    runs both phases inline so callers get a fully-processed incident in one call."""
    alert_out = ingest_alert(db, alert_in)
    process_incident(db, alert_out.incident_id)
    return alert_out
