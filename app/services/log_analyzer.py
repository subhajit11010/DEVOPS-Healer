"""
Module 2: Log Analyzer.

Collects logs related to an alert and summarizes: error message, service name,
time of failure, stack trace, affected endpoint -- exactly the fields the brief lists.

"""
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.models import LogEntry, Alert


def collect_logs(db: Session, alert: Alert, incident_id: str) -> LogEntry:
    payload = alert.raw_payload or {}

    error_message = (
        payload.get("annotations", {}).get("summary")
        or payload.get("message")
        or payload.get("title")
        or "No error message provided"
    )
    stack_trace = payload.get("stack_trace") or payload.get("exception")
    affected_endpoint = payload.get("endpoint") or payload.get("request_path")

    # TODO: real integration -- if stack_trace is missing, call out to the log
    # store (Datadog Logs API / Loki / CloudWatch) using alert.service_name and
    # a time window around alert.received_at to pull the actual trace.

    log_entry = LogEntry(
        incident_id=incident_id,
        service_name=alert.service_name,
        error_message=error_message,
        stack_trace=stack_trace,
        affected_endpoint=affected_endpoint,
        failure_time=datetime.now(timezone.utc),
        source=alert.source.value,
    )
    db.add(log_entry)
    db.commit()
    db.refresh(log_entry)
    return log_entry
