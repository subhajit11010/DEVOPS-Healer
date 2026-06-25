"""
Module 6: Approval Workflow.
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import models
from app.schemas.schemas import ActionOut, ActionApproveIn, ActionRejectIn
from app.services.audit import log_event
from app.services.tasks import dispatch_action_execution
from app.core.config import settings

router = APIRouter(prefix="/actions", tags=["actions"])


@router.get("", response_model=list[ActionOut])
def list_actions(db: Session = Depends(get_db), status: str | None = None):
    q = db.query(models.Action)
    if status:
        q = q.filter(models.Action.status == status)
    return q.order_by(models.Action.created_at.desc()).all()


@router.get("/{action_id}", response_model=ActionOut)
def get_action(action_id: str, db: Session = Depends(get_db)):
    action = db.query(models.Action).filter(models.Action.id == action_id).first()
    if not action:
        raise HTTPException(status_code=404, detail="Action not found")
    return action


@router.post("/{action_id}/approve", response_model=ActionOut)
def approve_action(action_id: str, body: ActionApproveIn, db: Session = Depends(get_db)):
    action = db.query(models.Action).filter(models.Action.id == action_id).first()
    if not action:
        raise HTTPException(status_code=404, detail="Action not found")
    if action.status != models.ActionStatus.RECOMMENDED:
        raise HTTPException(
            status_code=409,
            detail=f"Action is in status '{action.status.value}', only 'recommended' actions can be approved",
        )

    action.status = models.ActionStatus.APPROVED
    action.approved_by = body.approved_by
    action.approved_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(action)

    log_event(db, incident_id=action.incident_id, actor=body.approved_by,
               event_type="action.approved", details={"action_id": action_id, "notes": body.notes})

    # Update incident status to reflect what's happening
    incident = db.query(models.Incident).filter(models.Incident.id == action.incident_id).first()
    if incident:
        if settings.AUTOMATION_ENABLED:
            incident.status = models.IncidentStatus.ACTION_IN_PROGRESS
        else:
            # Automation disabled -- action is approved but won't execute,
            # so mark the incident as resolved (human acknowledged + approved the recommendation)
            incident.status = models.IncidentStatus.RESOLVED
            incident.resolved_at = datetime.now(timezone.utc)
        db.commit()

    if settings.AUTOMATION_ENABLED:
        dispatch_action_execution(action.id)
    else:
        log_event(db, incident_id=action.incident_id, actor="system",
                   event_type="action.execution_skipped_automation_disabled",
                   details={"action_id": action_id})

    db.refresh(action)
    return action


@router.post("/{action_id}/reject", response_model=ActionOut)
def reject_action(action_id: str, body: ActionRejectIn, db: Session = Depends(get_db)):
    action = db.query(models.Action).filter(models.Action.id == action_id).first()
    if not action:
        raise HTTPException(status_code=404, detail="Action not found")
    if action.status != models.ActionStatus.RECOMMENDED:
        raise HTTPException(
            status_code=409,
            detail=f"Action is in status '{action.status.value}', only 'recommended' actions can be rejected",
        )

    action.status = models.ActionStatus.REJECTED
    db.commit()
    db.refresh(action)

    # Close the incident when human explicitly rejects the recommendation
    incident = db.query(models.Incident).filter(models.Incident.id == action.incident_id).first()
    if incident:
        incident.status = models.IncidentStatus.CLOSED_NO_ACTION
        db.commit()

    log_event(db, incident_id=action.incident_id, actor=body.rejected_by,
               event_type="action.rejected", details={"action_id": action_id, "reason": body.reason})
    return action