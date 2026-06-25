"""
Celery task definitions + the dispatch helpers webhooks/actions actually call.

"""
import logging

from app.core.celery_app import celery_app
from app.core.config import settings
from app.db.session import SessionLocal
from app.models.models import Action, ActionStatus
from app.services import orchestrator, action_engine
from app.services.audit import log_event

logger = logging.getLogger(__name__)


@celery_app.task(
    name="app.services.tasks.process_incident_task",
    bind=True,
    max_retries=3,
    default_retry_delay=10,
)
def process_incident_task(self, incident_id: str) -> dict:
    """Steps 3-9 of the data flow (log collection, git context, AI reasoning,
    action recommendation, notification, audit), run in a worker. See
    orchestrator.process_incident / process_alert for the actual logic; this task
    is just the Celery wrapper + session + retry + failure auditing."""
    db = SessionLocal()
    try:
        orchestrator.process_incident(db, incident_id)
        return {"status": "ok", "incident_id": incident_id}

    except Exception as exc:  # noqa: BLE001
        logger.exception("process_incident_task failed for incident %s", incident_id)
        db.rollback()
        try:
            log_event(
                db, incident_id=incident_id, actor="system",
                event_type="alert_processing.failed",
                details={"error": str(exc), "attempt": self.request.retries + 1},
            )
        except Exception:  # noqa: BLE001 -- never let audit logging mask the original error
            logger.exception("Also failed to write audit log for the failure above")

        # After max_retries the incident is left in ANALYZING status, visible to
        # whoever's watching /incidents -- it doesn't silently disappear.
        raise self.retry(exc=exc)

    finally:
        db.close()


@celery_app.task(
    name="app.services.tasks.execute_action_task",
    bind=True,
    max_retries=1,
    default_retry_delay=5,
)
def execute_action_task(self, action_id: str) -> None:
    """Runs the Action Layer's execution step (Module 5) in a worker, AFTER
    approval. Still re-checks status == APPROVED inside action_engine.execute_action
    -- queuing this onto Celery doesn't relax the approval invariant, it just moves
    where the (already-approved) Kubernetes/GitHub/Docker calls physically run."""
    db = SessionLocal()
    try:
        action = db.query(Action).filter(Action.id == action_id).first()
        if not action:
            logger.warning("execute_action_task: action %s not found", action_id)
            return
        if action.status != ActionStatus.APPROVED:
            logger.warning("execute_action_task: action %s is '%s', not 'approved' -- refusing",
                            action_id, action.status.value)
            return
        action_engine.execute_action(db, action)
    except Exception as exc:  # noqa: BLE001
        logger.exception("execute_action_task failed for action %s", action_id)
        db.rollback()
        raise self.retry(exc=exc)
    finally:
        db.close()


def dispatch_incident_processing(incident_id: str) -> None:
    """Single entry point for callers (app/api/webhooks.py). Queues onto Celery
    when USE_CELERY=true; otherwise runs inline on a fresh session so the app
    works without Redis/a worker process."""
    if settings.USE_CELERY:
        process_incident_task.delay(incident_id)
    else:
        db = SessionLocal()
        try:
            orchestrator.process_incident(db, incident_id)
        finally:
            db.close()


def dispatch_action_execution(action_id: str) -> None:
    """Single entry point for callers (app/api/actions.py)."""
    if settings.USE_CELERY:
        execute_action_task.delay(action_id)
        return None
    db = SessionLocal()
    try:
        action = db.query(Action).filter(Action.id == action_id).first()
        if action and action.status == ActionStatus.APPROVED:
            action_engine.execute_action(db, action)
    finally:
        db.close()
