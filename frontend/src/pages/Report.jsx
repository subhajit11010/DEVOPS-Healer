import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api.js";
import { StatusBadge, formatTime } from "../format.jsx";

export default function Report() {
  const { id } = useParams();
  const [report, setReport] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    api.getIncidentReport(id).then(setReport).catch((err) => setError(err.message));
  }, [id]);

  if (error) return <div className="error-banner">Couldn't load the report ({error}).</div>;
  if (!report) return <div className="loading">Generating report…</div>;

  return (
    <div>
      <div className="page-header">
        <Link to={`/incidents/${id}`} className="muted" style={{ fontSize: 12 }}>← Back to incident</Link>
        <h1 style={{ marginTop: 8 }}>Incident report — {report.service_name}</h1>
        <p>Generated {formatTime(report.generated_at)}</p>
      </div>

      <div className="card">
        <h2>Status</h2>
        <StatusBadge status={report.status} />
      </div>

      <div className="card">
        <h2>Root cause</h2>
        <p>{report.root_cause_summary || "No root cause was identified."}</p>
      </div>

      <div className="card">
        <h2>Actions taken</h2>
        {report.actions_taken.length === 0 && <p className="muted">No actions were recommended for this incident.</p>}
        {report.actions_taken.map((action) => (
          <div key={action.id} style={{ display: "flex", justifyContent: "space-between", marginBottom: 8 }}>
            <span className="mono">{action.action_type.replace(/_/g, " ")} → {action.target_service}</span>
            <StatusBadge status={action.status} />
          </div>
        ))}
      </div>

      <div className="card">
        <h2>Timeline</h2>
        {report.timeline.map((item, i) => (
          <div className="timeline-item" key={i}>
            <div className="timeline-dot" />
            <div style={{ flex: 1 }}>
              <div>
                <span className="mono" style={{ fontWeight: 600 }}>{item.event}</span>{" "}
                <span className="faint">by {item.actor}</span>
              </div>
              <div className="faint" style={{ fontSize: 11 }}>{formatTime(item.timestamp)}</div>
            </div>
          </div>
        ))}
      </div>

      <div className="card">
        <h2>Prevention recommendations</h2>
        <ul style={{ margin: 0, paddingLeft: 18 }}>
          {report.prevention_recommendations.map((rec, i) => (
            <li key={i} style={{ marginBottom: 6, fontSize: 13 }}>{rec}</li>
          ))}
        </ul>
      </div>
    </div>
  );
}
