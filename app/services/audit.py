"""
Audit Layer.
"""
from sqlalchemy.orm import Session

from app.models.models import AuditLog


def log_event(db: Session, *, incident_id: str | None, actor: str, event_type: str,
              details: dict | None = None) -> AuditLog:
    entry = AuditLog(incident_id=incident_id, actor=actor, event_type=event_type, details=details or {})
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry
