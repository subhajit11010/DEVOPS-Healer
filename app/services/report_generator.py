"""Module 7: Incident Report Generator. Cause, action, timeline, prevention steps."""
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models import models
from app.schemas.schemas import IncidentReportOut, ActionOut


_PREVENTION_HINTS = {
    models.ErrorType.MEMORY_LEAK: ["Add memory profiling to CI", "Set pod memory limits with alerts at 80%"],
    models.ErrorType.DB_CONNECTION_FAILURE: ["Review connection pool sizing", "Add DB health check before traffic cutover"],
    models.ErrorType.DEPLOYMENT_FAILURE: ["Add automated smoke tests post-deploy", "Require canary rollout for this service"],
    models.ErrorType.API_TIMEOUT: ["Add autoscaling policy based on p95 latency", "Review upstream dependency SLAs"],
    models.ErrorType.DISK_SPACE: ["Add disk usage alerting at 70%", "Automate log/temp file rotation"],
    models.ErrorType.CONTAINER_CRASH: ["Add readiness/liveness probes", "Review resource requests vs. limits"],
}


def generate(db: Session, incident_id: str) -> IncidentReportOut | None:
    incident = db.query(models.Incident).filter(models.Incident.id == incident_id).first()
    if not incident:
        return None

    root_cause = (
        db.query(models.RootCause)
        .filter(models.RootCause.incident_id == incident_id)
        .order_by(models.RootCause.created_at.desc())
        .first()
    )
    actions = (
        db.query(models.Action)
        .filter(models.Action.incident_id == incident_id)
        .order_by(models.Action.created_at.asc())
        .all()
    )
    audit_entries = (
        db.query(models.AuditLog)
        .filter(models.AuditLog.incident_id == incident_id)
        .order_by(models.AuditLog.created_at.asc())
        .all()
    )

    timeline = [
        {"timestamp": e.created_at.isoformat() if e.created_at else None,
         "actor": e.actor, "event": e.event_type, "details": e.details}
        for e in audit_entries
    ]

    prevention = _PREVENTION_HINTS.get(incident.error_type, ["Add targeted monitoring for this failure mode"])

    return IncidentReportOut(
        incident_id=incident.id,
        service_name=incident.service_name,
        status=incident.status,
        root_cause_summary=root_cause.hypothesis if root_cause else None,
        timeline=timeline,
        actions_taken=[ActionOut.model_validate(a) for a in actions],
        prevention_recommendations=prevention,
        generated_at=datetime.now(timezone.utc),
    )
