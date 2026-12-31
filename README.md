# AgentOps — Autonomous AI Agent Monitoring & Evaluation

AgentOps is a self-hostable observability platform for AI-agent workloads. It ingests normalized execution records and OpenTelemetry Protocol (OTLP) HTTP/JSON spans, persists telemetry, calculates operational metrics, and runs explainable deterministic evaluations.

> **Release status:** MVP with working API, persistence, OTLP/HTTP JSON ingestion, React dashboard, distributed span-tree view, deterministic evaluators, Docker Compose and CI. This is not yet a fully hardened multi-tenant SaaS product; see [Known limitations](#known-limitations).

## Dashboard

![AgentOps dashboard preview](docs/dashboard-preview.svg)

The dashboard connects to the API with an API key and displays aggregate metrics, recent spans and parent-child relationships for traces represented in the latest returned page.

## Features

- API-key-protected normalized trace ingestion, trace listing/detail and evaluation endpoints.
- OTLP/HTTP JSON receiver at `POST /v1/traces`, with canonical trace/span ID decoding, parent-span retention and idempotent retry handling.
- Per-agent inventory and aggregate success, latency, token and cost metrics.
- Distributed trace explorer that groups returned OTLP spans and renders parent-child relationships; orphaned/cyclic components remain visible rather than disappearing.
- Three deterministic evaluators: execution success, non-empty output and a configurable-in-code $0.10 baseline cost budget.
- Persistent evaluation results with explanations.
- React 19 + TypeScript dashboard.
- PostgreSQL via Docker Compose; SQLite supported for local development and tests.
- Alembic migrations, pinned direct dependencies, Docker, setup/API/architecture docs and GitHub Actions CI.

## Architecture

```mermaid
flowchart LR
  A[AI agent / OpenTelemetry SDK] -->|OTLP HTTP JSON| B[FastAPI ingestion]
  B --> C[API key + request guard]
  C --> D[OTLP mapping + validation]
  D --> E[(PostgreSQL / SQLite)]
  E --> F[Deterministic evaluators]
  F --> E
  G[React dashboard] -->|metrics / traces| B
```

See [Architecture](docs/ARCHITECTURE.md), [API reference](docs/API.md) and [OTLP ingestion guide](docs/OTLP_INGESTION.md).

## Quick start

1. Copy `.env.example` to `.env` (PowerShell: `Copy-Item .env.example .env`).
2. Replace `API_KEY` with a unique random value of at least 32 characters.
3. Run `docker compose up --build`.
4. Open http://localhost:5173 and enter the API key.
5. Send an OTLP/HTTP JSON export to http://localhost:8000/v1/traces or use the normalized API; see [API docs](docs/API.md).

For beginner-friendly OS-specific instructions, prerequisites, configuration explanations, verification and troubleshooting, read [docs/SETUP_GUIDE.md](docs/SETUP_GUIDE.md).

## Evaluation and verification

The deterministic evaluator fixture contains six scenarios and 18 expected evaluator decisions; the baseline test currently achieves **18/18 (100%)** on those expected rule decisions. This is a small rule-correctness fixture, not a measure of semantic answer quality, factuality, safety or real-world agent success.

The repository CI workflow runs Python dependency checks/audit, compilation, Ruff, pytest, frontend dependency audit and the TypeScript/Vite production build. See the latest [GitHub Actions run](https://github.com/DadaKhalandar24/agentops-ai-monitoring-platform/actions).

## Tech stack

- Python 3.12, FastAPI, Pydantic, SQLAlchemy, Alembic, PostgreSQL
- React 19, TypeScript 5.8, Vite 6, Node.js 22
- OpenTelemetry Protocol HTTP/JSON
- Pytest, Ruff, pip-audit, npm audit, Docker Compose, GitHub Actions

## Security, privacy and cost

All trace, evaluation, metrics and OTLP ingestion endpoints require `X-API-Key`; `GET /health` is public. Request-body size limits and an in-memory per-process rate limiter are enabled. Production startup rejects weak placeholder API keys and wildcard CORS.

Telemetry can contain prompts, tool arguments, documents and model outputs. Do not send secrets or personal data unless your retention, access and legal controls explicitly permit it. Use TLS, managed secrets, restricted network access and a shared gateway/Redis rate limiter for production deployments. The dashboard keeps the API key in component state rather than localStorage.

No paid LLM API is called by the current evaluators. Runtime costs are the hosting, database, storage, network and telemetry volume chosen by the operator.

## Known limitations

- OTLP/HTTP JSON is supported; OTLP/gRPC is not implemented.
- The dashboard currently requests only the latest 30 trace records. A displayed distributed trace may therefore be partial when it has more spans than the page returns; use the API pagination parameters to retrieve additional records.
- The trace explorer is a read-only visualization; it does not yet offer trace-wide retrieval, filtering, export or live streaming.
- GenAI semantic conventions are evolving. Attribute mapping is best-effort and is not a guarantee of compatibility with every SDK/provider.
- No automatic LangGraph, CrewAI or OpenAI Agents SDK instrumentation and no distributed trace-context propagation library are included.
- Evaluators are deterministic baselines. They do not assess factual correctness, groundedness, helpfulness, toxicity or policy compliance; no LLM-as-a-judge is included.
- Authentication uses one shared API key. There are no user accounts, tenant isolation, RBAC or per-project credentials.
- Rate limiting is in-memory and per process; it is not shared across workers or replicas.
- No retention scheduler, alert delivery, SSO, audit export or production deployment/backup runbook is included.
- The dashboard preview is a static illustration; live values appear only after the API receives telemetry.

## License

MIT. See [LICENSE](LICENSE).
