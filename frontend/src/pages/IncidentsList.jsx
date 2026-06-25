import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import { StatusBadge, shortId, relativeTime } from "../format.jsx";

export default function IncidentsList() {
  const [incidents, setIncidents] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    let cancelled = false;
    api
      .listIncidents()
      .then((data) => !cancelled && setIncidents(data))
      .catch((err) => !cancelled && setError(err.message));
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <div>
      <div className="page-header">
        <h1>Incidents</h1>
        <p>Every alert the agent has triaged, newest first.</p>
      </div>

      {error && (
        <div className="error-banner">
          Couldn't reach the API ({error}). Is the backend running at the configured URL?
        </div>
      )}

      {!incidents && !error && <div className="loading">Loading incidents…</div>}

      {incidents && incidents.length === 0 && (
        <div className="empty-state">
          No incidents yet. Send a test alert to <code className="mono">POST /webhooks/manual</code> to see one here.
        </div>
      )}

      {incidents &&
        incidents.map((inc) => (
          <div key={inc.id} className={`status-row status-${inc.status}`} style={{ display: "flex", justifyContent: "space-between", gap: 12 }}>
            <Link to={`/incidents/${inc.id}`} style={{ flex: 1, color: "inherit", textDecoration: "none" }}>
              <div style={{ flex: 1 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 4 }}>
                  <span className="mono" style={{ fontWeight: 600 }}>{inc.service_name}</span>
                  <span className="badge badge-gray">{inc.error_type.replace(/_/g, " ")}</span>
                </div>
                <div className="muted" style={{ fontSize: 12 }}>
                  {inc.summary ? inc.summary.slice(0, 100) + (inc.summary.length > 100 ? "…" : "") : "Analysis pending…"}
                </div>
              </div>
            </Link>
            <div style={{ textAlign: "right", flexShrink: 0 }}>
              <StatusBadge status={inc.status} />
              <div className="faint mono" style={{ fontSize: 11, marginTop: 6 }}>
                {relativeTime(inc.started_at)} · {shortId(inc.id)}
              </div>
            </div>
          </div>
        ))}
    </div>
  );
}
