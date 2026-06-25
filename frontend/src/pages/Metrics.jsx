import { useEffect, useMemo, useState } from "react";
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, PieChart, Pie, Cell, CartesianGrid } from "recharts";
import { api } from "../api.js";

const STATUS_COLORS = {
  open: "#5a6473",
  analyzing: "#5b9dff",
  awaiting_approval: "#f5a623",
  action_in_progress: "#5b9dff",
  resolved: "#3dd68c",
  closed_no_action: "#5a6473",
};

const ACTION_COLORS = {
  recommended: "#f5a623",
  approved: "#5b9dff",
  rejected: "#ff5c5c",
  executing: "#5b9dff",
  succeeded: "#3dd68c",
  failed: "#ff5c5c",
};

export default function Metrics() {
  const [incidents, setIncidents] = useState(null);
  const [actions, setActions] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    Promise.all([api.listIncidents(), api.listActions()])
      .then(([inc, act]) => {
        setIncidents(inc);
        setActions(act);
      })
      .catch((err) => setError(err.message));
  }, []);

  const stats = useMemo(() => {
    if (!incidents || !actions) return null;

    const total = incidents.length;
    const resolved = incidents.filter((i) => i.status === "resolved");
    const awaitingApproval = incidents.filter((i) => i.status === "awaiting_approval").length;

    const mttrSamples = resolved
      .filter((i) => i.resolved_at)
      .map((i) => (new Date(i.resolved_at) - new Date(i.started_at)) / 60000);
    const mttrMinutes = mttrSamples.length
      ? (mttrSamples.reduce((a, b) => a + b, 0) / mttrSamples.length).toFixed(1)
      : null;

    const decidedActions = actions.filter((a) => a.status === "approved" || a.status === "rejected" || a.status === "succeeded" || a.status === "failed");
    const rejected = actions.filter((a) => a.status === "rejected").length;
    const falseActionRate = decidedActions.length ? ((rejected / decidedActions.length) * 100).toFixed(0) : null;

    const rollbacks = actions.filter((a) => a.action_type === "rollback_deployment");
    const succeededRollbacks = rollbacks.filter((a) => a.status === "succeeded").length;
    const rollbackRate = rollbacks.length ? ((succeededRollbacks / rollbacks.length) * 100).toFixed(0) : null;

    const errorTypeCounts = {};
    incidents.forEach((i) => {
      errorTypeCounts[i.error_type] = (errorTypeCounts[i.error_type] || 0) + 1;
    });
    const errorTypeData = Object.entries(errorTypeCounts).map(([name, count]) => ({
      name: name.replace(/_/g, " "),
      count,
    }));

    const statusCounts = {};
    incidents.forEach((i) => {
      statusCounts[i.status] = (statusCounts[i.status] || 0) + 1;
    });
    const statusData = Object.entries(statusCounts).map(([name, value]) => ({ name, value }));

    const actionStatusCounts = {};
    actions.forEach((a) => {
      actionStatusCounts[a.status] = (actionStatusCounts[a.status] || 0) + 1;
    });
    const actionStatusData = Object.entries(actionStatusCounts).map(([name, value]) => ({ name, value }));

    return {
      total,
      awaitingApproval,
      mttrMinutes,
      falseActionRate,
      rollbackRate,
      errorTypeData,
      statusData,
      actionStatusData,
    };
  }, [incidents, actions]);

  if (error) return <div className="error-banner">Couldn't load metrics ({error}).</div>;
  if (!stats) return <div className="loading">Crunching numbers…</div>;

  return (
    <div>
      <div className="page-header">
        <h1>Metrics</h1>
        <p>Computed from the incidents and actions currently in the database.</p>
      </div>

      <div className="metric-grid">
        <MetricCard value={stats.total} label="Total incidents" />
        <MetricCard value={stats.awaitingApproval} label="Awaiting approval" />
        <MetricCard
          value={stats.mttrMinutes !== null ? `${stats.mttrMinutes}m` : "—"}
          label="Mean time to recovery"
        />
        <MetricCard
          value={stats.falseActionRate !== null ? `${stats.falseActionRate}%` : "—"}
          label="False action rate (rejected)"
        />
        <MetricCard
          value={stats.rollbackRate !== null ? `${stats.rollbackRate}%` : "—"}
          label="Successful rollback rate"
        />
      </div>

      <div className="card">
        <h2>Incidents by error type</h2>
        {stats.errorTypeData.length === 0 ? (
          <p className="muted">No incidents yet.</p>
        ) : (
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={stats.errorTypeData} margin={{ top: 8, right: 8, left: -16, bottom: 8 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1f2630" vertical={false} />
              <XAxis dataKey="name" tick={{ fill: "#7c8798", fontSize: 11 }} interval={0} angle={-20} textAnchor="end" height={60} />
              <YAxis allowDecimals={false} tick={{ fill: "#7c8798", fontSize: 11 }} />
              <Tooltip contentStyle={{ background: "#161b25", border: "1px solid #1f2630", fontSize: 12 }} />
              <Bar dataKey="count" fill="#5b9dff" radius={[3, 3, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        )}
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16 }}>
        <div className="card">
          <h2>Incident status breakdown</h2>
          {stats.statusData.length === 0 ? (
            <p className="muted">No incidents yet.</p>
          ) : (
            <ResponsiveContainer width="100%" height={220}>
              <PieChart>
                <Pie data={stats.statusData} dataKey="value" nameKey="name" innerRadius={50} outerRadius={80} paddingAngle={2}>
                  {stats.statusData.map((entry) => (
                    <Cell key={entry.name} fill={STATUS_COLORS[entry.name] || "#5a6473"} />
                  ))}
                </Pie>
                <Tooltip
                  contentStyle={{ background: "#161b25", border: "1px solid #1f2630", fontSize: 12 }}
                  labelStyle={{ color: "#ffffff" }}
                  itemStyle={{ color: "#ffffff" }}
                />
              </PieChart>
            </ResponsiveContainer>
          )}
        </div>

        <div className="card">
          <h2>Action status breakdown</h2>
          {stats.actionStatusData.length === 0 ? (
            <p className="muted">No actions yet.</p>
          ) : (
            <ResponsiveContainer width="100%" height={220}>
              <PieChart>
                <Pie data={stats.actionStatusData} dataKey="value" nameKey="name" innerRadius={50} outerRadius={80} paddingAngle={2}>
                  {stats.actionStatusData.map((entry) => (
                    <Cell key={entry.name} fill={ACTION_COLORS[entry.name] || "#5a6473"} />
                  ))}
                </Pie>
                <Tooltip
                  contentStyle={{ background: "#161b25", border: "1px solid #1f2630", fontSize: 12 }}
                  labelStyle={{ color: "#ffffff" }}
                  itemStyle={{ color: "#ffffff" }}
                />
              </PieChart>
            </ResponsiveContainer>
          )}
        </div>
      </div>

      <p className="faint" style={{ fontSize: 12, marginTop: 8 }}>
        Detection time and root-cause accuracy aren't shown here — they need a labeled
        ground truth (when the alert actually fired vs. when a human confirms the
        diagnosis was right), which this MVP doesn't collect yet.
      </p>
    </div>
  );
}

function MetricCard({ value, label }) {
  return (
    <div className="metric-card">
      <div className="value">{value}</div>
      <div className="label">{label}</div>
    </div>
  );
}
