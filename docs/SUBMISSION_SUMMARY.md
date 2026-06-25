# Autonomous DevOps Infrastructure Healer — Submission Summary

## What this is

An AI agent that watches for production incidents, figures out what probably broke
and why, and recommends a fix — but never applies that fix without a human signing
off first. The brief asked for seven modules wired together into one pipeline:
alert intake, log analysis, AI root-cause reasoning, git history correlation, a
safe action engine, an approval workflow, and an incident report generator. All
seven exist and are wired together end to end; I've tried to be precise below
about which parts are running real logic against real APIs versus which parts are
intentionally simulated because they'd need infrastructure I don't have access to.

## How it works, in one pass

A monitoring tool (Prometheus, Sentry, Datadog, or a manual test call) posts an
alert to a webhook. That gets persisted immediately — alert and an incident record
go into Postgres before anything else happens, so nothing is lost even if a
downstream API is slow or down. From there the agent collects whatever log context
it has, pulls recent commits for that service from GitHub, and hands both to a
LangGraph state graph that classifies the error, looks for a correlated commit, and
produces a hypothesis with a confidence score. Based on the error type, it proposes
one action — restart, rollback, scale, clear cache, or escalate to a human — and
stores it with status `recommended`. Nothing executes at that point. A Slack
message goes out, the whole sequence gets written to an audit log, and the incident
sits in `awaiting_approval` until someone calls the approve endpoint. Only then,
and only if a global automation flag is on, does the action engine run.

## What's real

- The full FastAPI backend: routing, eight-table Postgres schema, Pydantic
  contracts, Alembic migrations (tested upgrade/downgrade round trip).
- The LangGraph reasoning graph, with a real call to the Anthropic API for the
  root-cause hypothesis. If that call fails for any reason — bad key, rate limit,
  network blip — it falls back to a deterministic rule-based hypothesis instead of
  crashing the pipeline. I tested this failure path directly with an invalid key.
- GitHub integration via PyGithub: pulls recent commits for the affected service,
  persists them so repeat lookups within the same window hit a DB cache instead of
  the API again, and falls back gracefully if the call fails.
- The approval workflow, which I treated as the safety-critical core of the whole
  project. An action can only move from `recommended` to `approved` through one
  endpoint, and the execution engine independently re-checks that status before
  touching anything — so even a bug elsewhere in the codebase can't skip the human
  in the loop. This is the one part I wrote tests for beyond manual smoke-testing.
- Celery-based async processing, with a synchronous fallback so the whole thing
  still runs without Redis or a worker process for quick local testing.
- 14 passing pytest tests covering the GitHub integration, the approval invariant,
  and the full pipeline end to end — all offline, no live API calls needed to run
  them.

## What's simulated, and why

- Restart/rollback/scale/clear-cache actions log what they *would* do and return a
  `simulated` result rather than calling real Kubernetes or Docker APIs. The code
  path and the TODOs for wiring in the real client calls are in
  `action_engine.py`, but actually exercising them needs a live cluster, which I
  don't have for this submission.
- Prometheus/Sentry/Datadog webhook parsing extracts a handful of common fields
  and keeps the rest as raw payload. Each tool has its own real schema, and I
  didn't have live alerts from any of them to parse against, so this is closer to
  "shaped right" than "production-accurate."

## The dashboard

`frontend/` is a React + Vite app with four screens: an incident list, an incident
detail page with the root cause hypothesis and Approve/Reject buttons, the
incident report, and a metrics page with charts for error-type distribution,
status breakdowns, mean time to recovery, and rollback success rate. It talks
directly to the real backend API — no mock data, no separate fixture layer. The
only backend change needed was adding a CORS allowlist. Two metrics from the
brief (detection time, root-cause accuracy) are deliberately left out rather than
faked, since they need labeled ground truth the backend doesn't capture yet.

## A decision I want to call out

The brief's data flow has the agent restart or roll back a service as one of its
steps. I read "do not allow direct production changes" as a hard constraint that
overrides that step rather than something to work around, so the action engine
checks approval status twice — once at the API boundary, once again right before
execution — instead of once. It felt safer to make that redundant than to rely on
a single gate.

## How to run it

```bash
cp .env.example .env
docker compose up -d db redis
pip install -r requirements.txt --break-system-packages
alembic upgrade head
uvicorn app.main:app --reload
```

Then `curl -X POST localhost:8000/webhooks/prometheus -d @docs/sample_payloads/prometheus_alert.json`
and follow the incident through `/incidents/{id}` → approve the action → pull
`/incidents/{id}/report` — or do the same thing through the dashboard:

```bash
cd frontend && cp .env.example .env && npm install && npm run dev
```

`pytest` runs the backend test suite without needing any of the above running.
Full architecture notes, the data flow diagram, and the raw schema are in
`docs/ARCHITECTURE.md` and `docs/db_schema.sql`.

## If I kept going

Real Kubernetes execution would be next, since that's the piece that actually
needs live infra to validate. After that, accurate per-source webhook parsing,
then auth on the dashboard (right now approval just takes a free-text name) and
a live-updating incident list instead of one that needs a refresh.
