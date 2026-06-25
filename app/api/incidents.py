"""Read endpoints over incidents, logs, and root causes."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import models
from app.schemas.schemas import IncidentOut, IncidentDetailOut, LogEntryOut, RootCauseOut, ActionOut

router = APIRouter(prefix="/incidents", tags=["incidents"])


@router.get("", response_model=list[IncidentOut])
def list_incidents(db: Session = Depends(get_db), limit: int = 50):
    return (
        db.query(models.Incident)
        .order_by(models.Incident.started_at.desc())
        .limit(limit)
        .all()
    )


@router.get("/{incident_id}", response_model=IncidentDetailOut)
def get_incident(incident_id: str, db: Session = Depends(get_db)):
    incident = db.query(models.Incident).filter(models.Incident.id == incident_id).first()
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")

    latest_root_cause = (
        db.query(models.RootCause)
        .filter(models.RootCause.incident_id == incident_id)
        .order_by(models.RootCause.created_at.desc())
        .first()
    )
    recommended_actions = (
        db.query(models.Action)
        .filter(models.Action.incident_id == incident_id)
        .order_by(models.Action.created_at.desc())
        .all()
    )

    detail = IncidentDetailOut.model_validate(incident)
    detail.root_cause = RootCauseOut.model_validate(latest_root_cause) if latest_root_cause else None
    detail.recommended_actions = [ActionOut.model_validate(a) for a in recommended_actions]
    return detail


@router.get("/{incident_id}/logs", response_model=list[LogEntryOut])
def get_incident_logs(incident_id: str, db: Session = Depends(get_db)):
    return db.query(models.LogEntry).filter(models.LogEntry.incident_id == incident_id).all()
