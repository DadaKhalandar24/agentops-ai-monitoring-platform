# AgentOps — Autonomous AI Agent Monitoring & Evaluation

AgentOps is a self-hostable platform for collecting AI-agent execution telemetry, tracking latency/token/cost signals, and evaluating runs with reproducible baseline checks.

> **Status:** active MVP. The API, relational persistence, deterministic evaluation, dashboard, CI and OTLP/HTTP JSON ingestion are implemented. OTLP/gRPC, automatic framework instrumentation, multi-tenant auth and LLM-as-a-judge remain limitations.

## Dashboard

![AgentOps dashboard preview](docs/dashboard-preview.svg)

## Features

- Authenticated normalized trace ingestion and trace listing/detail endpoints.
- Native OTLP/HTTP JSON receiver at `POST /v1/traces`; each span is stored independently using its trace and span IDs.
- Per-agent execution inventory and aggregate success, latency, token and cost metrics.
- Three deterministic evaluators: execution success, non-empty output and baseline cost budget.
- Persistent evaluation results with explanations.
- Responsive React dashboard with recent execution table and agent inventory.
- PostgreSQL via Docker Compose; SQLite option for local development and tests.
- Pinned Python/Node dependencies, Docker, API docs and GitHub Actions CI.

## Architecture

```mermaid
flowchart LR
  A[AI Agent / OTel SDK] -->|OTLP JSON| B[FastAPI /v1/traces]
  B --> C[Validation and API-key auth]
  C --> D[(PostgreSQL)]
  D --> E[Rule Evaluators]
  E --> D
  F[React Dashboard] -->|Metrics / traces| B
```

See [Architecture](docs/ARCHITECTURE.md), [API reference](docs/API.md) and [OTLP ingestion guide](docs/OTLP_INGESTION.md).

## Quick start

1. `cp .env.example .env` (PowerShell: `Copy-Item .env.example .env`).
2. Replace `API_KEY` in `.env` with a strong random secret.
3. Run `docker compose up --build`.
4. Open http://localhost:5173 and enter the API key.
5. Send a normalized trace or OTLP/HTTP JSON export; see [API docs](docs/API.md).

For detailed beginner instructions, local non-Docker setup and troubleshooting, see [docs/SETUP_GUIDE.md](docs/SETUP_GUIDE.md).

## Evaluation results

The deterministic evaluator dataset contains six examples and 18 expected rule decisions; the existing baseline is 18/18. The OTLP parser and API have focused unit/integration tests for span mapping, malformed payloads, auth, retry idempotency and persistence. GitHub Actions is the authoritative runtime validation for this branch. These checks do not measure semantic answer correctness or LLM quality.

## Tech stack

- Python 3.12, FastAPI, Pydantic, SQLAlchemy, PostgreSQL
- React 19, TypeScript 5.8, Vite 6
- OpenTelemetry Protocol JSON envelope; GenAI attributes are mapped opportunistically because conventions are still evolving
- Alembic, Pytest, Ruff, Docker Compose, GitHub Actions CI

## Security and cost

All ingestion and metrics endpoints require an API key. Keep telemetry free of secrets and sensitive personal data; configure SDK content capture conservatively. API-key auth is a single shared credential, not enterprise identity management. Core features do not call paid LLM APIs; infrastructure and database hosting costs depend on deployment size.

## Known limitations

- OTLP/HTTP JSON only; OTLP/gRPC is not implemented.
- Each span is represented as a separate AgentOps record; parent IDs are retained, but the UI does not yet render distributed span trees.
- GenAI semantic conventions are evolving; mappings are optional and not a universal compatibility guarantee.
- No automatic LangGraph/CrewAI/OpenAI Agents SDK instrumentation or distributed trace context propagation.
- Evaluators are deterministic baselines and cannot judge factual correctness, helpfulness or policy compliance; no LLM-as-a-judge or dataset experiments.
- Single shared API key; no user accounts, tenant isolation, RBAC or per-project credentials.
- Rate limiting is bounded in memory and per process; use a gateway or shared Redis limiter for multi-worker or multi-instance deployments.
- No retention scheduler, export pipeline, alerting, shared distributed rate limiting or full production deployment hardening yet.
- Dashboard preview image is a static design preview; live data appears after the API is configured and receives traces.

## License

MIT. See [LICENSE](LICENSE).
