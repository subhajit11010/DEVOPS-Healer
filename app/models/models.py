"""
SQLAlchemy ORM models implementing the 8 tables specified in the project brief:
incidents, logs, root_causes, actions, rollback_history, deployments, alerts, audit_logs.
"""
import enum
import uuid

from sqlalchemy import (
    Column, String, Text, DateTime, ForeignKey, Enum, Boolean, Integer, JSON
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.db.session import Base


def gen_uuid():
    return str(uuid.uuid4())



class AlertSource(str, enum.Enum):
    PROMETHEUS = "prometheus"
    SENTRY = "sentry"
    DATADOG = "datadog"
    KUBERNETES = "kubernetes"
    CICD = "cicd"
    CLOUD_MONITOR = "cloud_monitor"
    MANUAL = "manual"


class ErrorType(str, enum.Enum):
    SERVER_500 = "server_500"
    HIGH_CPU = "high_cpu"
    MEMORY_LEAK = "memory_leak"
    DB_CONNECTION_FAILURE = "db_connection_failure"
    CONTAINER_CRASH = "container_crash"
    DEPLOYMENT_FAILURE = "deployment_failure"
    API_TIMEOUT = "api_timeout"
    DISK_SPACE = "disk_space_issue"
    UNKNOWN = "unknown"


class IncidentStatus(str, enum.Enum):
    OPEN = "open"
    ANALYZING = "analyzing"
    AWAITING_APPROVAL = "awaiting_approval"
    ACTION_IN_PROGRESS = "action_in_progress"
    RESOLVED = "resolved"
    CLOSED_NO_ACTION = "closed_no_action"


class ActionType(str, enum.Enum):
    RESTART_CONTAINER = "restart_container"
    SCALE_SERVICE = "scale_service"
    ROLLBACK_DEPLOYMENT = "rollback_deployment"
    CLEAR_CACHE = "clear_cache"
    CREATE_GITHUB_ISSUE = "create_github_issue"
    NOTIFY_ENGINEER = "notify_engineer"


class ActionStatus(str, enum.Enum):
    RECOMMENDED = "recommended"   # default on creation -- never starts elsewhere
    APPROVED = "approved"         # set only by POST /actions/{id}/approve
    REJECTED = "rejected"
    EXECUTING = "executing"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class DeploymentStatus(str, enum.Enum):
    SUCCESS = "success"
    FAILED = "failed"
    ROLLED_BACK = "rolled_back"



class Alert(Base):
    __tablename__ = "alerts"

    id = Column(UUID(as_uuid=False), primary_key=True, default=gen_uuid)
    source = Column(Enum(AlertSource), nullable=False)
    service_name = Column(String(255), nullable=False, index=True)
    raw_payload = Column(JSON, nullable=False)
    received_at = Column(DateTime(timezone=True), server_default=func.now())
    incident_id = Column(UUID(as_uuid=False), ForeignKey("incidents.id"), nullable=True)

    incident = relationship("Incident", back_populates="alerts")


class Incident(Base):
    __tablename__ = "incidents"

    id = Column(UUID(as_uuid=False), primary_key=True, default=gen_uuid)
    service_name = Column(String(255), nullable=False, index=True)
    error_type = Column(Enum(ErrorType), nullable=False, default=ErrorType.UNKNOWN)
    status = Column(Enum(IncidentStatus), nullable=False, default=IncidentStatus.OPEN)
    summary = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), server_default=func.now())
    resolved_at = Column(DateTime(timezone=True), nullable=True)

    alerts = relationship("Alert", back_populates="incident")
    logs = relationship("LogEntry", back_populates="incident")
    root_causes = relationship("RootCause", back_populates="incident")
    actions = relationship("Action", back_populates="incident")
    audit_logs = relationship("AuditLog", back_populates="incident")


class LogEntry(Base):
    """Module 2: Log Analyzer output -- structured logs related to an incident."""
    __tablename__ = "logs"

    id = Column(UUID(as_uuid=False), primary_key=True, default=gen_uuid)
    incident_id = Column(UUID(as_uuid=False), ForeignKey("incidents.id"), nullable=False)
    service_name = Column(String(255), nullable=False)
    error_message = Column(Text, nullable=True)
    stack_trace = Column(Text, nullable=True)
    affected_endpoint = Column(String(500), nullable=True)
    failure_time = Column(DateTime(timezone=True), nullable=True)
    source = Column(String(100), nullable=True)  # e.g. "stdout", "datadog", "k8s-events"
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    incident = relationship("Incident", back_populates="logs")


class RootCause(Base):
    """Module 3: AI Reasoning Layer output."""
    __tablename__ = "root_causes"

    id = Column(UUID(as_uuid=False), primary_key=True, default=gen_uuid)
    incident_id = Column(UUID(as_uuid=False), ForeignKey("incidents.id"), nullable=False)
    hypothesis = Column(Text, nullable=False)
    confidence = Column(Integer, nullable=False, default=0)  # 0-100
    contributing_commit_sha = Column(String(64), nullable=True)
    reasoning_trace = Column(JSON, nullable=True)  # LangGraph intermediate steps
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    incident = relationship("Incident", back_populates="root_causes")


class Deployment(Base):
    """Module 4: Git Analysis Layer reference data -- recent deploys/commits."""
    __tablename__ = "deployments"

    id = Column(UUID(as_uuid=False), primary_key=True, default=gen_uuid)
    service_name = Column(String(255), nullable=False, index=True)
    commit_sha = Column(String(64), nullable=False)
    author = Column(String(255), nullable=True)
    message = Column(Text, nullable=True)
    deployed_at = Column(DateTime(timezone=True), nullable=False)
    status = Column(Enum(DeploymentStatus), nullable=False, default=DeploymentStatus.SUCCESS)


class Action(Base):
    """
    Module 5/6: Safe Action Engine + Approval Workflow.

    SAFETY INVARIANT: rows are only ever inserted with status=RECOMMENDED.
    Only POST /actions/{id}/approve may set status=APPROVED, and only the
    action engine reading status=APPROVED may execute. See README "Core safety
    constraint" section.
    """
    __tablename__ = "actions"

    id = Column(UUID(as_uuid=False), primary_key=True, default=gen_uuid)
    incident_id = Column(UUID(as_uuid=False), ForeignKey("incidents.id"), nullable=False)
    action_type = Column(Enum(ActionType), nullable=False)
    target_service = Column(String(255), nullable=False)
    status = Column(Enum(ActionStatus), nullable=False, default=ActionStatus.RECOMMENDED)
    rationale = Column(Text, nullable=True)
    requested_by_ai = Column(Boolean, default=True)
    approved_by = Column(String(255), nullable=True)
    approved_at = Column(DateTime(timezone=True), nullable=True)
    executed_at = Column(DateTime(timezone=True), nullable=True)
    result = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    incident = relationship("Incident", back_populates="actions")
    rollback_entries = relationship("RollbackHistory", back_populates="action")


class RollbackHistory(Base):
    __tablename__ = "rollback_history"

    id = Column(UUID(as_uuid=False), primary_key=True, default=gen_uuid)
    action_id = Column(UUID(as_uuid=False), ForeignKey("actions.id"), nullable=False)
    service_name = Column(String(255), nullable=False)
    from_commit_sha = Column(String(64), nullable=True)
    to_commit_sha = Column(String(64), nullable=True)
    success = Column(Boolean, default=False)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    action = relationship("Action", back_populates="rollback_entries")


class AuditLog(Base):
    """
    Module: Audit Layer. Append-only. Every state transition in the system
    (alert received, analysis started, root cause generated, action recommended,
    action approved/rejected, action executed, notification sent) writes a row here.
    """
    __tablename__ = "audit_logs"

    id = Column(UUID(as_uuid=False), primary_key=True, default=gen_uuid)
    incident_id = Column(UUID(as_uuid=False), ForeignKey("incidents.id"), nullable=True)
    actor = Column(String(255), nullable=False)  # "system", "ai-agent", or a user email
    event_type = Column(String(100), nullable=False)  # e.g. "action.approved"
    details = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    incident = relationship("Incident", back_populates="audit_logs")
