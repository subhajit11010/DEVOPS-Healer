# Healer Dashboard

React + Vite dashboard for the Autonomous DevOps Infrastructure Healer backend.
Three screens, all reading from and writing to the real FastAPI API — nothing here
is mocked or hardcoded.

- **Incidents** (`/`) — every incident the agent has triaged, with a colored status
  strip (the same visual language used throughout: amber = awaiting approval, green
  = resolved, blue = in progress, gray = open/closed).
- **Incident detail** (`/incidents/:id`) — root cause hypothesis, collected logs,
  and the recommended action(s) with **Approve** / **Reject** buttons. Approving
  requires typing your name/email first — that's what gets recorded as `approved_by`
  in the backend's audit log, same as the API contract requires.
- **Report** (`/incidents/:id/report`) — the Module 7 incident report: root cause,
  actions taken, full audit timeline, prevention recommendations.
- **Metrics** (`/metrics`) — charts and KPI cards computed client-side from the
  incidents/actions currently in the database: incident counts by error type and
  status, action outcome breakdown, mean time to recovery, false-action (rejected)
  rate, and rollback success rate. Detection-time and root-cause-accuracy metrics
  from the brief aren't shown — they need a labeled ground truth the backend
  doesn't collect yet, and faking them would be misleading.

## Running it

```bash
cd frontend
cp .env.example .env
npm install
npm run dev
```

Requires the backend running and reachable at `VITE_API_BASE_URL` (default
`http://localhost:8000`). The backend's CORS config already allows the Vite dev
server's default origin (`http://localhost:5173`) — see `CORS_ALLOWED_ORIGINS` in
the backend's `.env` if you change ports.

`npm run build` produces a static `dist/` you can serve from anywhere (nginx, S3 +
CloudFront, etc.) — point `VITE_API_BASE_URL` at your deployed backend before
building for that target.

## Design notes

Dark "ops console" theme — IBM Plex Mono for IDs/status/technical values, Inter for
prose, a 4px colored left-edge strip on every incident/action row as the one
recurring signature element (amber/green/red/blue/gray map directly to the
backend's status enums, so the color vocabulary is consistent everywhere it
appears). No animation beyond simple hover/transition states; this is a tool
engineers will stare at during an incident, not a marketing page.

## What's not here

No auth/login screen — the backend doesn't have user accounts yet, only a free-text
`approved_by` field. No real-time updates (the incident list doesn't auto-refresh
from a websocket; you'd refresh or re-navigate to see a newly-arrived alert).
Both are reasonable next steps once the backend has the supporting endpoints.
