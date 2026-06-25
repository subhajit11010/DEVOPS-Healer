# Architecture

## Module-to-code mapping

| Brief Module | Code location | Status |
|---|---|---|
| Module 1: Alert Webhook Receiver | `app/api/webhooks.py` | Real (parsing stubbed per-source) |
| Module 2: Log Analyzer | `app/services/log_analyzer.py` | Real (log-store fetch stubbed) |
| Module 3: Root Cause Analysis (AI Reasoning Layer) | `app/services/agents/root_cause_graph.py` | Real graph, mock LLM by default |
| Module 4: Git Commit Checker | `app/services/git_analyzer.py` | Real (GitHub API call implemented + tested) |
| Module 5: Safe Action Engine | `app/services/action_engine.py` | Real dispatch, simulated execution |
| Module 6: Approval Workflow | `app/api/actions.py` + `Action.status` invariant | Fully real |
| Module 7: Incident Report Generator | `app/services/report_generator.py` | Fully real |
| Notification Layer | `app/services/notifier.py` | Real (Slack), email TODO |
| Dashboard | `frontend/` (React + Vite) | Real — incidents, detail/approve, report, metrics |
| Audit Layer | `app/services/audit.py`, `AuditLog` model | Fully real |

## Layers (brief's "Main Components") → directories

- **Alert Input Layer** → `app/api/webhooks.py`
- **Log Collection Layer** → `app/services/log_analyzer.py`
- **AI Reasoning Layer** → `app/services/agents/root_cause_graph.py`
- **Git Analysis Layer** → `app/services/git_analyzer.py`
- **Action Layer** → `app/services/action_engine.py`
- **Notification Layer** → `app/services/notifier.py`
- **Audit Layer** → `app/services/audit.py`

## API contract summary

| Method | Path | Purpose |
|---|---|---|
| POST | `/webhooks/prometheus` `/sentry` `/datadog` `/kubernetes` `/manual` | Module 1: receive alert, kicks off full pipeline synchronously |
| GET | `/incidents` | List recent incidents |
| GET | `/incidents/{id}` | Incident detail incl. root cause + recommended actions |
| GET | `/incidents/{id}/logs` | Logs collected for an incident |
| GET | `/incidents/{id}/report` | Module 7: full incident report |
| GET | `/actions` | List actions, optional `?status=` filter |
| GET | `/actions/{id}` | Single action detail |
| POST | `/actions/{id}/approve` | **Only** path that moves RECOMMENDED → APPROVED, then executes if `AUTOMATION_ENABLED` |
| POST | `/actions/{id}/reject` | Moves RECOMMENDED → REJECTED |
| GET | `/health` | Liveness + shows current `AUTOMATION_ENABLED` value |

Full request/response schemas: `app/schemas/schemas.py`. FastAPI also auto-serves
this as OpenAPI/Swagger at `/docs` once the app is running.

## Database migrations

Schema is managed by Alembic (`alembic/`), generated from `app/models/models.py`
via autogenerate. `alembic/versions/a86d824f8818_initial_schema.py` creates all 8
tables; verified to upgrade and downgrade cleanly (round-tripped against a throwaway
SQLite DB during development).

- Local dev with the SQLite fallback: `app/main.py`'s startup hook calls
  `Base.metadata.create_all()` for convenience -- no need to run Alembic by hand.
- Postgres (docker-compose, or any real deployment): `create_all()` is skipped;
  the `api` container in `docker-compose.yml` runs `alembic upgrade head` before
  starting `uvicorn`. This is the actual schema source of truth.
- New migrations: after changing a model, run
  `alembic revision --autogenerate -m "describe the change"`, review the generated
  file (autogenerate doesn't always get enum/constraint diffs perfectly right),
  then `alembic upgrade head`.

## Database schema

See `docs/db_schema.sql` for the raw DDL-equivalent reference (mirrors
`app/models/models.py` exactly — the SQLAlchemy models are the source of truth;
this file is for quick reading without spinning up Python).

## Dashboard

`frontend/` — React + Vite, talking to the backend's existing REST API (nothing
new added to the backend except a CORS allowlist). Four screens:

- **Incidents** — list view, color-coded by status.
- **Incident detail** — root cause hypothesis, collected logs, recommended
  action(s) with Approve/Reject. Approve requires an approver name, which is
  exactly what `POST /actions/{id}/approve` requires — the UI doesn't bypass or
  soften the approval contract, it just makes it usable by a human.
- **Report** — Module 7's incident report rendered as a page (root cause,
  actions taken, audit timeline, prevention recommendations).
- **Metrics** — charts (Recharts) computed client-side from `/incidents` and
  `/actions`: error-type distribution, status breakdowns, mean time to recovery,
  rejected-action rate, rollback success rate. Detection-time and root-cause-
  accuracy metrics from the brief are intentionally omitted — they need labeled
  ground truth the backend doesn't capture yet, and a fabricated number would be
  worse than an honest gap.

No new backend logic was needed for this — the existing API contracts in
`app/schemas/schemas.py` were already shaped right for a UI to consume directly.

## Security requirements → enforcement points

| Brief requirement | Enforcement |
|---|---|
| Strict permission control | `Action.status` state machine; only `/actions/{id}/approve` can authorize execution |
| Human approval for production changes | Same as above — `action_engine.execute_action` independently re-checks `status == APPROVED` |
| Secure cloud credentials | All credentials read from env vars via `app/core/config.py`, never hardcoded or logged |
| Limited command execution | `AUTOMATION_ENABLED` flag defaults to `False`; action handlers are simulated until explicitly enabled |
| Complete audit logs | `app/services/audit.py` — every state transition in the orchestrator and approval flow writes an `AuditLog` row |

## Known simplifications in this skeleton (call these out to your mentor/reviewer)

1. ~~The orchestrator runs synchronously inside the webhook request~~ — now queued
   onto Celery (`app/services/tasks.py`, `app/core/celery_app.py`) when
   `USE_CELERY=true`. Webhooks call `ingest_alert()` (fast DB writes only) then
   `dispatch_incident_processing()`, which enqueues `process_incident_task` rather
   than blocking on LLM/GitHub API latency. Falls back to inline execution when
   `USE_CELERY=false` (default), so local dev works without a running worker.
2. Source-specific webhook parsing (Prometheus Alertmanager / Sentry / Datadog) is
   minimal — it extracts a few common fields and stores the rest as `raw_payload`.
   Each has its own real payload schema that should be parsed properly.
3. The LLM call in the AI Reasoning Layer is real (Anthropic API, `app/services/agents/root_cause_graph.py::_call_llm_real`)
   when `ANTHROPIC_API_KEY` is set, with a deterministic rule-based mock as fallback
   when no key is set OR if the live API call fails for any reason (bad key, rate
   limit, network error) — the pipeline degrades gracefully rather than crashing.
4. The Git Commit Checker is real (PyGithub, `app/services/git_analyzer.py`) when
   `GITHUB_TOKEN`/`GITHUB_REPO` are set: it fetches recent commits, persists them
   as `Deployment` rows (so repeat lookups for the same service hit the DB cache
   instead of re-calling the API), and falls back to mock data if the API call
   fails or credentials aren't configured.
5. Kubernetes/Docker/GitHub action *execution* (not analysis) is still simulated
   (returns a `"status": "simulated"` result) rather than calling real infra, even
   when `AUTOMATION_ENABLED=true` — the TODOs in `action_engine.py` show exactly
   where to add the real client calls. This is the one remaining piece that
   genuinely needs live cluster/registry credentials to implement and test.

## Tests

`pytest` (14 tests, all passing, fully offline — no real network calls):

- `tests/test_git_analyzer.py` — GitHub integration: mock-mode fallback when no
  credentials are set, real-API-success persisting `Deployment` rows, DB-cache
  hit avoiding a second API call, and graceful fallback when the GitHub API call
  itself raises (mocked failure, not a real outage).
- `tests/test_approval_workflow.py` — the approval safety invariant: the action
  engine refuses to execute unapproved/rejected actions even when called
  directly (bypassing the API), the API rejects re-approving or approving a
  non-recommended action (409), approver identity is required (422 if blank),
  and a successful approval writes the expected audit log entry.
- `tests/test_orchestrator_e2e.py` — the full webhook → log collection → GitHub
  context → AI reasoning → action recommendation → audit-trail pipeline, with a
  mocked GitHub commit that the mock-LLM root-cause hypothesis correctly cites,
  plus the no-GitHub-context fallback path.

`tests/conftest.py` gives every test an isolated in-memory SQLite DB (via a
FastAPI dependency override on `get_db`), so tests never touch the dev SQLite
file or require Postgres/Redis running.
