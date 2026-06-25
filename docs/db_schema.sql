-- Reference DDL mirroring app/models/models.py. The SQLAlchemy models are the
-- source of truth (and what Alembic migrations are generated from); this file
-- exists for quick reading without spinning up Python.

CREATE TABLE incidents (
    id UUID PRIMARY KEY,
    service_name VARCHAR(255) NOT NULL,
    error_type VARCHAR(50) NOT NULL DEFAULT 'unknown',
    status VARCHAR(50) NOT NULL DEFAULT 'open',
    summary TEXT,
    started_at TIMESTAMPTZ DEFAULT now(),
    resolved_at TIMESTAMPTZ
);

CREATE TABLE alerts (
    id UUID PRIMARY KEY,
    source VARCHAR(50) NOT NULL,
    service_name VARCHAR(255) NOT NULL,
    raw_payload JSONB NOT NULL,
    received_at TIMESTAMPTZ DEFAULT now(),
    incident_id UUID REFERENCES incidents(id)
);

CREATE TABLE logs (
    id UUID PRIMARY KEY,
    incident_id UUID NOT NULL REFERENCES incidents(id),
    service_name VARCHAR(255) NOT NULL,
    error_message TEXT,
    stack_trace TEXT,
    affected_endpoint VARCHAR(500),
    failure_time TIMESTAMPTZ,
    source VARCHAR(100),
    created_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE root_causes (
    id UUID PRIMARY KEY,
    incident_id UUID NOT NULL REFERENCES incidents(id),
    hypothesis TEXT NOT NULL,
    confidence INTEGER NOT NULL DEFAULT 0,
    contributing_commit_sha VARCHAR(64),
    reasoning_trace JSONB,
    created_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE deployments (
    id UUID PRIMARY KEY,
    service_name VARCHAR(255) NOT NULL,
    commit_sha VARCHAR(64) NOT NULL,
    author VARCHAR(255),
    message TEXT,
    deployed_at TIMESTAMPTZ NOT NULL,
    status VARCHAR(50) NOT NULL DEFAULT 'success'
);

CREATE TABLE actions (
    id UUID PRIMARY KEY,
    incident_id UUID NOT NULL REFERENCES incidents(id),
    action_type VARCHAR(50) NOT NULL,
    target_service VARCHAR(255) NOT NULL,
    status VARCHAR(50) NOT NULL DEFAULT 'recommended',  -- see approval workflow invariant
    rationale TEXT,
    requested_by_ai BOOLEAN DEFAULT TRUE,
    approved_by VARCHAR(255),
    approved_at TIMESTAMPTZ,
    executed_at TIMESTAMPTZ,
    result JSONB,
    created_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE rollback_history (
    id UUID PRIMARY KEY,
    action_id UUID NOT NULL REFERENCES actions(id),
    service_name VARCHAR(255) NOT NULL,
    from_commit_sha VARCHAR(64),
    to_commit_sha VARCHAR(64),
    success BOOLEAN DEFAULT FALSE,
    notes TEXT,
    created_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE audit_logs (
    id UUID PRIMARY KEY,
    incident_id UUID REFERENCES incidents(id),
    actor VARCHAR(255) NOT NULL,
    event_type VARCHAR(100) NOT NULL,
    details JSONB,
    created_at TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX idx_alerts_service_name ON alerts(service_name);
CREATE INDEX idx_incidents_service_name ON incidents(service_name);
CREATE INDEX idx_logs_incident_id ON logs(incident_id);
CREATE INDEX idx_actions_incident_id ON actions(incident_id);
CREATE INDEX idx_deployments_service_name ON deployments(service_name);
CREATE INDEX idx_audit_logs_incident_id ON audit_logs(incident_id);
