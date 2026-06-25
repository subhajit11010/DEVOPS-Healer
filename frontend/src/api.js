const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail || JSON.stringify(body);
    } catch {
      /* no JSON body */
    }
    throw new Error(`${res.status}: ${detail}`);
  }
  if (res.status === 204) return null;
  return res.json();
}

export const api = {
  listIncidents: () => request("/incidents"),
  deleteService: (serviceName) => request(`/services/${encodeURIComponent(serviceName)}`, { method: "DELETE" }),
  getIncident: (id) => request(`/incidents/${id}`),
  getIncidentLogs: (id) => request(`/incidents/${id}/logs`),
  getIncidentReport: (id) => request(`/incidents/${id}/report`),
  listActions: (status) => request(`/actions${status ? `?status=${status}` : ""}`),
  approveAction: (id, approvedBy, notes) =>
    request(`/actions/${id}/approve`, {
      method: "POST",
      body: JSON.stringify({ approved_by: approvedBy, notes }),
    }),
  rejectAction: (id, rejectedBy, reason) =>
    request(`/actions/${id}/reject`, {
      method: "POST",
      body: JSON.stringify({ rejected_by: rejectedBy, reason }),
    }),
  health: () => request("/health"),
};

export { API_BASE };
