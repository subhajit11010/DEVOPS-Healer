"""
Module 5: Safe Action Engine.

"""
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.models import Action, ActionStatus, ActionType, RollbackHistory
from app.services.audit import log_event


class ActionNotApprovedError(Exception):
    pass


def execute_action(db: Session, action: Action) -> Action:
    if action.status != ActionStatus.APPROVED:
        raise ActionNotApprovedError(
            f"Refusing to execute action {action.id}: status is '{action.status.value}', not 'approved'."
        )
    if not settings.AUTOMATION_ENABLED:
        raise ActionNotApprovedError(
            "Refusing to execute: AUTOMATION_ENABLED is false (see Deployment Plan: "
            "keep execution disabled until enough testing is completed)."
        )

    action.status = ActionStatus.EXECUTING
    db.commit()

    try:
        result = _dispatch(action)
        action.status = ActionStatus.SUCCEEDED
        action.result = result
        action.executed_at = datetime.now(timezone.utc)
        log_event(db, incident_id=action.incident_id, actor="action-engine",
                   event_type="action.succeeded", details=result)
    except Exception as exc:  # noqa: BLE001 -- intentionally broad, this is the execution boundary
        action.status = ActionStatus.FAILED
        action.result = {"error": str(exc)}
        log_event(db, incident_id=action.incident_id, actor="action-engine",
                   event_type="action.failed", details={"error": str(exc)})

    db.commit()
    db.refresh(action)
    return action


def _dispatch(action: Action) -> dict:
    handlers = {
        ActionType.RESTART_CONTAINER: _restart_container,
        ActionType.SCALE_SERVICE: _scale_service,
        ActionType.ROLLBACK_DEPLOYMENT: _rollback_deployment,
        ActionType.CLEAR_CACHE: _clear_cache,
        ActionType.CREATE_GITHUB_ISSUE: _create_github_issue,
        ActionType.NOTIFY_ENGINEER: _notify_engineer,
    }
    handler = handlers.get(action.action_type)
    if not handler:
        raise ValueError(f"No handler registered for action type {action.action_type}")
    return handler(action)


def _restart_container(action: Action) -> dict:
    # TODO: real integration -- Kubernetes Python client, e.g.:
    # from kubernetes import client, config
    # config.load_kube_config()
    # apps_v1 = client.AppsV1Api()
    # apps_v1.patch_namespaced_deployment(name=action.target_service, namespace="default",
    #     body={"spec": {"template": {"metadata": {"annotations":
    #         {"kubectl.kubernetes.io/restartedAt": datetime.utcnow().isoformat()}}}}})
    return {"action": "restart_container", "target": action.target_service, "status": "simulated"}


def _scale_service(action: Action) -> dict:
    # TODO: real integration -- apps_v1.patch_namespaced_deployment_scale(...)
    return {"action": "scale_service", "target": action.target_service, "status": "simulated"}


def _rollback_deployment(action: Action) -> dict:
    # TODO: real integration -- trigger CI/CD rollback (e.g. re-deploy previous tag/SHA
    # via GitHub Actions workflow_dispatch, or kubectl rollout undo)
    return {"action": "rollback_deployment", "target": action.target_service, "status": "simulated"}


def _clear_cache(action: Action) -> dict:
    # TODO: real integration -- e.g. redis_client.flushdb() against the target's cache instance
    return {"action": "clear_cache", "target": action.target_service, "status": "simulated"}


def _create_github_issue(action: Action) -> dict:
    # TODO: real integration -- PyGithub repo.create_issue(title=..., body=action.rationale)
    return {"action": "create_github_issue", "target": action.target_service, "status": "simulated"}


def _notify_engineer(action: Action) -> dict:
    from app.services.notifier import send_slack_message
    send_slack_message(f"Manual attention needed for {action.target_service}: {action.rationale}")
    return {"action": "notify_engineer", "target": action.target_service, "status": "sent"}


def record_rollback(db: Session, action: Action, from_sha: str | None, to_sha: str | None, success: bool, notes: str = "") -> RollbackHistory:
    entry = RollbackHistory(
        action_id=action.id, service_name=action.target_service,
        from_commit_sha=from_sha, to_commit_sha=to_sha, success=success, notes=notes,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry
