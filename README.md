# Autonomous DevOps Infrastructure Healer

An AI-powered incident management agent that monitors production systems, identifies root causes using LLM reasoning and git history correlation, and recommends safe recovery actions — with a mandatory human approval gate before anything touches infrastructure.

Built with FastAPI, LangGraph, PostgreSQL, Celery, React, and the Anthropic + GitHub APIs.

---

## What it does

When a production alert fires (from Prometheus, Sentry, Datadog, or any monitoring tool), the agent:

1. **Receives the alert** via webhook and persists it immediately — nothing is lost even if downstream APIs are slow
2. **Collects log context** — error message, stack trace, affected endpoint
3. **Fetches recent commits** from GitHub for the affected service — looks for code changes that correlate with the timing of the incident
4. **Runs AI root-cause analysis** — a LangGraph state graph classifies the error type, correlates it with recent git history, and calls Claude to generate a hypothesis with a confidence score
5. **Recommends a safe action** — restart, rollback, scale, clear cache, or escalate — stored as `recommended`, never executed automatically
6. **Notifies via Slack** — sends the hypothesis and recommended action to a configured channel
7. **Waits for human approval** — an engineer reviews and approves or rejects through the dashboard or API
8. **Generates an incident report** — root cause, actions taken, full audit timeline, prevention recommendations

```
Monitoring Tool (Prometheus/Sentry/Datadog)
        │  webhook POST
        ▼
  Alert Intake → Log Collection → GitHub Commit Check
                                        │
                                        ▼
                              LangGraph AI Reasoning
                              (Claude root-cause analysis)
                                        │
                                        ▼
                           Action Recommended (status: recommended)
                                        │
                                        ▼
                              Slack Notification
                                        │
                                        ▼
                         Human Approves via Dashboard/API
                                        │
                                        ▼
                         Action Executed + Incident Report
```

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | FastAPI + Python 3.11 |
| AI Framework | LangGraph (state graph) + Anthropic Claude API |
| Git Integration | PyGithub (GitHub REST API) |
| Database | PostgreSQL + SQLAlchemy + Alembic |
| Queue | Redis + Celery |
| Notifications | Slack Incoming Webhooks |
| Dashboard | React + Vite + Recharts |
| Containerization | Docker + Docker Compose |
| Testing | pytest (14 tests, fully offline) |

---

## Project Structure

```
devops-healer/
├── app/
│   ├── api/              # FastAPI routers (webhooks, incidents, actions, reports)
│   ├── core/             # Config, Celery app
│   ├── db/               # SQLAlchemy session
│   ├── models/           # ORM models (8 tables)
│   ├── schemas/          # Pydantic request/response contracts
│   └── services/
│       ├── agents/       # LangGraph root-cause reasoning graph
│       ├── action_engine.py
│       ├── audit.py
│       ├── git_analyzer.py
│       ├── log_analyzer.py
│       ├── notifier.py
│       ├── orchestrator.py
│       ├── report_generator.py
│       └── tasks.py      # Celery tasks
├── alembic/              # Database migrations
├── frontend/             # React dashboard
│   └── src/
│       ├── pages/        # IncidentsList, IncidentDetail, Report, Metrics
│       ├── api.js
│       ├── format.jsx
│       └── styles.css
├── tests/
│   ├── conftest.py
│   ├── test_git_analyzer.py
│   ├── test_approval_workflow.py
│   └── test_orchestrator_e2e.py
└── docs/
    ├── ARCHITECTURE.md
    ├── db_schema.sql
    ├── SUBMISSION_SUMMARY.md
    └── sample_payloads/
```

---

## Modules

| Module | Location | Description |
|---|---|---|
| 1. Alert Webhook Receiver | `app/api/webhooks.py` | Accepts alerts from Prometheus, Sentry, Datadog, Kubernetes, or manual POST |
| 2. Log Analyzer | `app/services/log_analyzer.py` | Extracts error message, stack trace, affected endpoint from alert payload |
| 3. AI Reasoning (LangGraph) | `app/services/agents/root_cause_graph.py` | 4-node state graph: classify → git context → Claude hypothesis → recommend action |
| 4. Git Commit Checker | `app/services/git_analyzer.py` | Fetches recent commits via GitHub API, DB-cached, graceful fallback |
| 5. Safe Action Engine | `app/services/action_engine.py` | Dispatches restart/rollback/scale/cache-clear — refuses execution unless status is `approved` |
| 6. Approval Workflow | `app/api/actions.py` | Only endpoint that can move action from `recommended` → `approved`. Double-enforced. |
| 7. Incident Report Generator | `app/services/report_generator.py` | Full report: root cause, actions, audit timeline, prevention steps |
| Notification Layer | `app/services/notifier.py` | Slack webhook notifications |
| Audit Layer | `app/services/audit.py` | Append-only log of every state transition |

---

## Safety Design

The brief's hard requirement — *"do not allow direct production changes, require admin approval"* — is enforced at **two independent levels**:

1. **API level** (`app/api/actions.py`) — only `POST /actions/{id}/approve` can set status to `approved`
2. **Execution level** (`app/services/action_engine.py`) — `execute_action()` independently re-checks `status == APPROVED` before calling any infrastructure API, regardless of how it was invoked

Even if a bug elsewhere in the codebase called `execute_action()` directly, it would refuse to run if the status wasn't explicitly approved. A global `AUTOMATION_ENABLED` flag (default `false`) provides a third gate.

---

## Error Types Detected

| Error | Detection |
|---|---|
| 500 Server Error | `"500"` or `"internal server error"` in message |
| Memory Leak / OOM | `"out of memory"`, `"memoryerror"`, `"oom"` |
| Database Connection Failure | `"connection refused"` + `"db"` or `"database"` |
| Container Crash | `"crashloopbackoff"` or `"container"` + `"crash"` |
| Deployment Failure | `"deploy"` + `"fail"` or `"error"` |
| API Timeout | `"timeout"` + `"api"` |
| Disk Space Issue | `"no space left"` or `"disk"` |

---

## Dashboard Screens

- **Incidents** (`/`) — color-coded list (amber = awaiting approval, green = resolved)
- **Incident Detail** (`/incidents/:id`) — hypothesis, logs, approve/reject with audit trail
- **Incident Report** (`/incidents/:id/report`) — full Module 7 report
- **Metrics** (`/metrics`) — charts: error-type distribution, status breakdown, MTTR, rejection rate, rollback success rate

---

## Getting Started

### Prerequisites

- Docker Desktop
- Node.js 18+ (for the dashboard)
- Anthropic API key (`sk-ant-...`)
- GitHub personal access token (with `repo` scope)
- Slack Incoming Webhook URL (optional but recommended)

### 1. Clone and configure

```bash
git clone https://github.com/your-username/devops-healer.git
cd devops-healer
cp .env.example .env
```

Open `.env` and fill in:

```env
DATABASE_URL=postgresql://healer:healer@db:5432/devops_healer
REDIS_URL=redis://redis:6379/0
USE_CELERY=false

ANTHROPIC_API_KEY=sk-ant-...
ANTHROPIC_MODEL=claude-sonnet-4-6

GITHUB_TOKEN=ghp_...
GITHUB_REPO=your-username/your-repo

SLACK_WEBHOOK_URL=https://hooks.slack.com/services/...

AUTOMATION_ENABLED=false
```

> **Note:** `db` and `redis` are Docker Compose service hostnames — use `localhost` instead if running without Docker.

### 2. Start the backend

```bash
docker compose up -d db redis
docker compose up api worker
```

The `api` container runs `alembic upgrade head` automatically before starting.

### 3. Verify it's running

```bash
curl http://localhost:8000/health
# {"status":"ok","automation_enabled":false}
```

### 4. Start the dashboard

```bash
cd frontend
cp .env.example .env
npm install
npm run dev
```

Open **http://localhost:5173**

### 5. Send a test alert

**Linux/Mac:**
```bash
curl -X POST http://localhost:8000/webhooks/prometheus \
  -H "Content-Type: application/json" \
  -d @docs/sample_payloads/prometheus_alert.json
```

**Windows PowerShell:**
```powershell
Invoke-RestMethod -Uri http://localhost:8000/webhooks/manual `
  -Method Post `
  -ContentType "application/json" `
  -Body '{"source":"manual","service_name":"checkout-api","message":"500 Internal Server Error","severity":"critical","raw_payload":{"stack_trace":"connection refused to database orders","endpoint":"/pay","summary":"500 Internal Server Error on /pay"}}'
```

Then open the dashboard, click into the incident, and approve the recommended action.

---

## Running Tests

```bash
pip install -r requirements.txt
pytest
```

14 tests, all offline — no real API calls, no Docker required. Uses an isolated in-memory SQLite DB per test via FastAPI dependency override.

Test coverage:
- `test_git_analyzer.py` — mock fallback, real API success + DB caching, graceful failure
- `test_approval_workflow.py` — safety invariant: engine refuses unapproved/rejected actions, API enforces state machine
- `test_orchestrator_e2e.py` — full webhook → analysis → recommendation pipeline with mocked GitHub

---

## API Reference

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/webhooks/prometheus` | Prometheus alert |
| `POST` | `/webhooks/sentry` | Sentry alert |
| `POST` | `/webhooks/datadog` | Datadog alert |
| `POST` | `/webhooks/kubernetes` | Kubernetes event |
| `POST` | `/webhooks/manual` | Manual test alert |
| `GET` | `/incidents` | List all incidents |
| `GET` | `/incidents/{id}` | Incident detail + root cause + actions |
| `GET` | `/incidents/{id}/logs` | Collected logs |
| `GET` | `/incidents/{id}/report` | Full incident report |
| `GET` | `/actions` | List actions (`?status=recommended`) |
| `POST` | `/actions/{id}/approve` | Approve a recommended action |
| `POST` | `/actions/{id}/reject` | Reject a recommended action |
| `GET` | `/health` | API health + automation status |

Full interactive docs at **http://localhost:8000/docs** (FastAPI auto-generated Swagger UI).

---

## Environment Variables

| Variable | Required | Description |
|---|---|---|
| `DATABASE_URL` | No | Defaults to SQLite if unset |
| `REDIS_URL` | No | Required only if `USE_CELERY=true` |
| `USE_CELERY` | No | `false` = process alerts inline (default) |
| `ANTHROPIC_API_KEY` | No | Real LLM reasoning; falls back to mock if unset |
| `ANTHROPIC_MODEL` | No | Default: `claude-sonnet-4-6` |
| `GITHUB_TOKEN` | No | Real commit history; falls back to mock if unset |
| `GITHUB_REPO` | No | Format: `username/repo-name` |
| `SLACK_WEBHOOK_URL` | No | Slack notifications; logs to console if unset |
| `AUTOMATION_ENABLED` | No | `false` = approve but don't execute (default, safe) |
| `CORS_ALLOWED_ORIGINS` | No | Default: `http://localhost:5173` |

---

## Known Limitations

- **Kubernetes/Docker execution is simulated** — the decision and approval pipeline is real; the actual `kubectl` / Docker SDK calls are stubbed pending a live cluster
- **Webhook payload parsing is generic** — Prometheus, Sentry, and Datadog each have their own payload schema; this project does a best-effort extraction rather than fully parsing each one
- **No authentication** — the approval workflow records an approver name but doesn't verify identity; auth is a natural next step
- **No real-time updates** — the dashboard polls on navigation rather than using WebSockets

---

## License

MIT