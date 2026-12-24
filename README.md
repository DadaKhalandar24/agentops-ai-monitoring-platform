# AgentOps — Autonomous AI Agent Monitoring & Evaluation

AgentOps is a self-hostable starter platform for collecting AI-agent execution summaries, tracking latency/token/cost signals, and evaluating runs with reproducible baseline checks.

> **Status:** initial MVP. The API, relational persistence, rule-based evaluation, dashboard and CI are implemented. Native OTLP ingestion, framework auto-instrumentation, multi-tenant auth and LLM-as-a-judge are not yet implemented; see [Known limitations](#known-limitations).

## Dashboard

![AgentOps dashboard preview](docs/dashboard-preview.svg)

## Features

- Authenticated trace ingestion and trace listing/detail endpoints.
- Per-agent execution inventory and aggregate success, latency, token and cost metrics.
- Three deterministic evaluators: execution success, non-empty output and baseline cost budget.
- Persistent evaluation results with explanations.
- Responsive React dashboard with recent execution table and agent inventory.
- PostgreSQL via Docker Compose; SQLite option for local development and tests.
- Pinned Python/Node dependencies, Docker, API docs and GitHub Actions CI.

## Architecture

```mermaid
flowchart LR
  A[AI Agent] -->|Trace JSON + API key| B[FastAPI]
  B --> C[Validation and Auth]
  C --> D[(PostgreSQL)]
  D --> E[Rule Evaluators]
  E --> D
  F[React Dashboard] -->|Metrics / traces| B
```

See [Architecture](docs/ARCHITECTURE.md) and [API reference](docs/API.md).

## Quick start

1. `cp .env.example .env` (PowerShell: `Copy-Item .env.example .env`).
2. Replace `API_KEY` in `.env` with a strong random secret.
3. Run `docker compose up --build`.
4. Open http://localhost:5173 and enter the API key.
5. Send a trace using the example in [docs/API.md](docs/API.md).

For detailed beginner instructions, local non-Docker setup and troubleshooting, see [docs/SETUP_GUIDE.md](docs/SETUP_GUIDE.md).

## Evaluation results

The repository includes API tests plus a six-example evaluator dataset (18 expected rule decisions). In the current local run, all 9 API tests and the 18/18 deterministic evaluator decisions pass. This measures implementation agreement with the explicit rules only; it is not a benchmark of semantic answer correctness or LLM quality.

## Tech stack

- Python 3.12, FastAPI, Pydantic, SQLAlchemy, PostgreSQL
- React 19, TypeScript 5.8, Vite 6
- Alembic-managed schema migrations and unique database constraints
- Pytest, Ruff, Docker Compose, GitHub Actions CI

## Security and cost

All trace and metrics endpoints require an API key. Keep trace payloads free of secrets and sensitive personal data. API-key auth is a single shared credential, not enterprise identity management. Core features do not call paid LLM APIs; infrastructure and database hosting costs depend on deployment size. Optional future model-based evaluation will incur provider costs.

## Known limitations

- No native OTLP/HTTP or OTLP/gRPC receiver yet; ingestion currently uses the documented normalized JSON API.
- No automatic LangGraph/CrewAI/OpenAI Agents SDK instrumentation or distributed trace context propagation.
- Evaluators are deterministic baselines and cannot judge factual correctness, helpfulness or policy compliance.
- No LLM-as-a-judge, dataset experiments, prompt versioning or regression comparison UI.
- Single shared API key; no user accounts, tenant isolation, RBAC or per-project credentials.
- Rate limiting is bounded in memory and per process; use a gateway or shared Redis limiter for multi-worker or multi-instance production deployments.
- Request bodies are bounded before parsing, including streamed bodies; retain reverse-proxy request-size limits as defense in depth.
- No retention scheduler, export pipeline, alerting, shared distributed rate limiting or full production deployment hardening yet.
- Dashboard preview image is a static design preview; live data appears after the API is configured and receives traces.

## License

MIT. See [LICENSE](LICENSE).
