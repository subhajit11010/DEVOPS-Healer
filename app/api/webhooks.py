"""
Module 1: Alert Webhook Receiver.

"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.models import AlertSource
from app.schemas.schemas import AlertIn, AlertOut
from app.services.orchestrator import ingest_alert, process_incident
from app.services.tasks import dispatch_incident_processing
from app.core.config import settings

router = APIRouter(prefix="/webhooks", tags=["alerts"])


def _ingest_and_queue(db: Session, alert_in: AlertIn) -> AlertOut:
    alert_out = ingest_alert(db, alert_in)
    if settings.USE_CELERY:
        # Heavy work (log fetch, LLM call, git API, Slack) happens off the request
        # path in a worker -- see services/tasks.py. Caller gets the alert/incident
        # id back immediately and can poll GET /incidents/{id} for
        # status=="awaiting_approval" once analysis lands.
        dispatch_incident_processing(alert_out.incident_id)
    else:
        # No worker running: process inline using THIS request's own db session,
        # not a separate one -- a fresh SessionLocal() here would, in tests (and
        # any setup using a non-default DB), point at a different database than
        # the one ingest_alert() just wrote to.
        process_incident(db, alert_out.incident_id)
    return alert_out


@router.post("/prometheus", response_model=AlertOut)
def prometheus_webhook(payload: dict, db: Session = Depends(get_db)):
    # TODO: real integration -- parse Prometheus Alertmanager's `alerts[]` array shape
    alert_in = AlertIn(
        source=AlertSource.PROMETHEUS,
        service_name=payload.get("labels", {}).get("service", "unknown"),
        message=payload.get("annotations", {}).get("summary", "Prometheus alert"),
        severity=payload.get("labels", {}).get("severity", "unknown"),
        raw_payload=payload,
    )
    return _ingest_and_queue(db, alert_in)


@router.post("/sentry", response_model=AlertOut)
def sentry_webhook(payload: dict, db: Session = Depends(get_db)):
    # TODO: real integration -- parse Sentry's issue webhook shape
    alert_in = AlertIn(
        source=AlertSource.SENTRY,
        service_name=payload.get("project", "unknown"),
        message=payload.get("message", "Sentry error"),
        severity=payload.get("level", "error"),
        raw_payload=payload,
    )
    return _ingest_and_queue(db, alert_in)


@router.post("/datadog", response_model=AlertOut)
def datadog_webhook(payload: dict, db: Session = Depends(get_db)):
    # TODO: real integration -- parse Datadog monitor notification shape
    alert_in = AlertIn(
        source=AlertSource.DATADOG,
        service_name=payload.get("host", "unknown"),
        message=payload.get("title", "Datadog alert"),
        severity=payload.get("alert_type", "unknown"),
        raw_payload=payload,
    )
    return _ingest_and_queue(db, alert_in)


@router.post("/kubernetes", response_model=AlertOut)
def kubernetes_webhook(payload: dict, db: Session = Depends(get_db)):
    # TODO: real integration -- parse K8s event watch shape (e.g. CrashLoopBackOff)
    alert_in = AlertIn(
        source=AlertSource.KUBERNETES,
        service_name=payload.get("involvedObject", {}).get("name", "unknown"),
        message=payload.get("reason", "Kubernetes event"),
        severity="unknown",
        raw_payload=payload,
    )
    return _ingest_and_queue(db, alert_in)


@router.post("/manual", response_model=AlertOut)
def manual_alert(alert_in: AlertIn, db: Session = Depends(get_db)):
    """Lets an engineer or the test suite inject an alert directly with the
    normalized shape, bypassing source-specific parsing."""
    return _ingest_and_queue(db, alert_in)
