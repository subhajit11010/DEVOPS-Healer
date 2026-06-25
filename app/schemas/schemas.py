"""
Pydantic schemas -- these ARE the API contract.
"""
from datetime import datetime
from typing import Optional, Any

from pydantic import BaseModel, Field

from app.models.models import (
    AlertSource, ErrorType, IncidentStatus, ActionType, ActionStatus, DeploymentStatus,
)



class AlertIn(BaseModel):
    """
    Generic normalized shape. Source-specific webhook handlers (prometheus, sentry,
    datadog, kubernetes) translate their native payload into this before persisting --
    see app/api/webhooks.py. This keeps everything downstream source-agnostic.
    """
    source: AlertSource
    service_name: str
    message: str
    severity: Optional[str] = "unknown"
    raw_payload: dict[str, Any]


class AlertOut(BaseModel):
    id: str
    source: AlertSource
    service_name: str
    received_at: datetime
    incident_id: Optional[str] = None

    class Config:
        from_attributes = True




class IncidentOut(BaseModel):
    id: str
    service_name: str
    error_type: ErrorType
    status: IncidentStatus
    summary: Optional[str] = None
    started_at: datetime
    resolved_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class IncidentDetailOut(IncidentOut):
    """Full incident view including nested root cause + recommended actions."""
    root_cause: Optional["RootCauseOut"] = None
    recommended_actions: list["ActionOut"] = Field(default_factory=list)



class LogEntryOut(BaseModel):
    id: str
    service_name: str
    error_message: Optional[str] = None
    stack_trace: Optional[str] = None
    affected_endpoint: Optional[str] = None
    failure_time: Optional[datetime] = None
    source: Optional[str] = None

    class Config:
        from_attributes = True




class RootCauseOut(BaseModel):
    id: str
    incident_id: str
    hypothesis: str
    confidence: int = Field(ge=0, le=100)
    contributing_commit_sha: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True



class DeploymentOut(BaseModel):
    id: str
    service_name: str
    commit_sha: str
    author: Optional[str] = None
    message: Optional[str] = None
    deployed_at: datetime
    status: DeploymentStatus

    class Config:
        from_attributes = True



class ActionOut(BaseModel):
    id: str
    incident_id: str
    action_type: ActionType
    target_service: str
    status: ActionStatus
    rationale: Optional[str] = None
    approved_by: Optional[str] = None
    approved_at: Optional[datetime] = None
    executed_at: Optional[datetime] = None
    result: Optional[dict[str, Any]] = None
    created_at: datetime

    class Config:
        from_attributes = True


class ActionApproveIn(BaseModel):
    """Body for POST /actions/{id}/approve -- approver identity is required,
    never inferred, so the audit log always has a real accountable name."""
    approved_by: str = Field(..., min_length=1, description="Email or username of the approving engineer")
    notes: Optional[str] = None


class ActionRejectIn(BaseModel):
    rejected_by: str = Field(..., min_length=1)
    reason: Optional[str] = None



class IncidentReportOut(BaseModel):
    incident_id: str
    service_name: str
    status: IncidentStatus
    root_cause_summary: Optional[str] = None
    timeline: list[dict[str, Any]]
    actions_taken: list[ActionOut]
    prevention_recommendations: list[str] = Field(default_factory=list)
    generated_at: datetime


IncidentDetailOut.model_rebuild()
