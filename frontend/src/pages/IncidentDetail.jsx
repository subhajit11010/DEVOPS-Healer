import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api.js";
import { StatusBadge, formatTime, shortId } from "../format.jsx";

export default function IncidentDetail() {
  const { id } = useParams();
  const [incident, setIncident] = useState(null);
  const [logs, setLogs] = useState(null);
  const [error, setError] = useState(null);
  const [busyActionId, setBusyActionId] = useState(null);
  const [approverName, setApproverName] = useState("");
  const [actionError, setActionError] = useState(null);

  const load = () => {
    api.getIncident(id).then(setIncident).catch((err) => setError(err.message));
    api.getIncidentLogs(id).then(setLogs).catch(() => {});
  };

  useEffect(load, [id]);

  async function handleApprove(actionId) {
    if (!approverName.trim()) {
      setActionError("Enter your name or email before approving — it's recorded in the audit log.");
      return;
    }
    setActionError(null);
    setBusyActionId(actionId);
    try {
      await api.approveAction(actionId, approverName.trim());
      load();
    } catch (err) {
      setActionError(err.message);
    } finally {
      setBusyActionId(null);
    }
  }

  async function handleReject(actionId) {
    if (!approverName.trim()) {
      setActionError("Enter your name or email before rejecting — it's recorded in the audit log.");
      return;
    }
    setActionError(null);
    setBusyActionId(actionId);
    try {
      await api.rejectAction(actionId, approverName.trim());
      load();
    } catch (err) {
      setActionError(err.message);
    } finally {
      setBusyActionId(null);
    }
  }

  if (error) {
    return <div className="error-banner">Couldn't load this incident ({error}).</div>;
  }
  if (!incident) {
    return <div className="loading">Loading incident…</div>;
  }

  const pendingActions = incident.recommended_actions.filter((a) => a.status === "recommended");
  const decidedActions = incident.recommended_actions.filter((a) => a.status !== "recommended");

  return (
    <div>
      <div className="page-header">
        <Link to="/" className="muted" style={{ fontSize: 12 }}>← All incidents</Link>
        <h1 style={{ marginTop: 8 }}>{incident.service_name}</h1>
        <p>
          <span className="mono">{shortId(incident.id)}</span> · opened {formatTime(incident.started_at)}
        </p>
      </div>

      <div className="card">
        <h2>Status</h2>
        <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
          <StatusBadge status={incident.status} />
          <span className="badge badge-gray">{incident.error_type.replace(/_/g, " ")}</span>
        </div>
      </div>

      <div className="card">
        <h2>Root cause hypothesis</h2>
        {incident.root_cause ? (
          <>
            <code className="hypothesis">{incident.root_cause.hypothesis}</code>
            <div style={{ marginTop: 10, display: "flex", gap: 16 }} className="muted">
              <span>Confidence: <span className="mono">{incident.root_cause.confidence}%</span></span>
              {incident.root_cause.contributing_commit_sha && (
                <span>
                  Suspect commit: <span className="mono">{incident.root_cause.contributing_commit_sha.slice(0, 10)}</span>
                </span>
              )}
            </div>
          </>
        ) : (
          <p className="muted">Analysis still in progress…</p>
        )}
      </div>

      {logs && logs.length > 0 && (
        <div className="card">
          <h2>Collected logs</h2>
          {logs.map((log) => (
            <div key={log.id} style={{ marginBottom: 10 }}>
              <div className="mono" style={{ fontSize: 13 }}>{log.error_message}</div>
              {log.affected_endpoint && (
                <div className="muted" style={{ fontSize: 12 }}>endpoint: {log.affected_endpoint}</div>
              )}
              {log.stack_trace && (
                <code className="hypothesis" style={{ marginTop: 6, fontSize: 12 }}>{log.stack_trace}</code>
              )}
            </div>
          ))}
        </div>
      )}

      <div className="card">
        <h2>Recommended actions</h2>

        {incident.recommended_actions.length === 0 && (
          <p className="muted">No action has been recommended yet.</p>
        )}

        {pendingActions.length > 0 && (
          <div className="field" style={{ maxWidth: 320, marginBottom: 16 }}>
            <label>Your name or email (recorded in the audit log)</label>
            <input
              value={approverName}
              onChange={(e) => setApproverName(e.target.value)}
              placeholder="you@example.com"
            />
          </div>
        )}

        {actionError && <div className="error-banner">{actionError}</div>}

        {pendingActions.map((action) => (
          <div key={action.id} style={{ marginBottom: 14, paddingBottom: 14, borderBottom: "1px solid var(--border)" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12 }}>
              <div>
                <div className="mono" style={{ fontWeight: 600, marginBottom: 4 }}>
                  {action.action_type.replace(/_/g, " ")} → {action.target_service}
                </div>
                <div className="muted" style={{ fontSize: 13 }}>{action.rationale}</div>
              </div>
              <StatusBadge status={action.status} />
            </div>
            <div style={{ marginTop: 10, display: "flex", gap: 8 }}>
              <button
                className="btn btn-approve"
                disabled={busyActionId === action.id}
                onClick={() => handleApprove(action.id)}
              >
                {busyActionId === action.id ? "Approving…" : "Approve"}
              </button>
              <button
                className="btn btn-reject"
                disabled={busyActionId === action.id}
                onClick={() => handleReject(action.id)}
              >
                Reject
              </button>
            </div>
          </div>
        ))}

        {decidedActions.map((action) => (
          <div key={action.id} style={{ marginBottom: 10, display: "flex", justifyContent: "space-between" }}>
            <div>
              <span className="mono">{action.action_type.replace(/_/g, " ")} → {action.target_service}</span>
              {action.approved_by && (
                <div className="faint" style={{ fontSize: 12 }}>by {action.approved_by} at {formatTime(action.approved_at)}</div>
              )}
            </div>
            <StatusBadge status={action.status} />
          </div>
        ))}
      </div>

      <div className="card">
        <h2>Report</h2>
        <Link to={`/incidents/${incident.id}/report`} className="btn">View full incident report</Link>
      </div>
    </div>
  );
}
