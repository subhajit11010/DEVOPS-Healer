"""Module 7: Incident Report Generator."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.schemas import IncidentReportOut
from app.services import report_generator

router = APIRouter(prefix="/incidents", tags=["reports"])


@router.get("/{incident_id}/report", response_model=IncidentReportOut)
def get_incident_report(incident_id: str, db: Session = Depends(get_db)):
    report = report_generator.generate(db, incident_id)
    if not report:
        raise HTTPException(status_code=404, detail="Incident not found")
    return report
