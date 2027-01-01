# AgentOps — Autonomous AI Agent Monitoring & Evaluation

AgentOps is a self-hostable observability platform for AI-agent workloads. It ingests normalized execution records and OTLP/HTTP JSON spans, stores telemetry, evaluates agent runs and provides tenant-scoped live monitoring.

## Features

- FastAPI ingestion API, PostgreSQL/SQLite persistence and React/TypeScript dashboard.
- OTLP/HTTP JSON ingestion and distributed parent-child trace explorer.
- Deterministic execution, output and cost evaluators.
- Optional OpenAI-compatible LLM-as-a-judge with JSON rubric scoring and a labelled benchmark runner.
- Dependency-light LangGraph and CrewAI wrappers for `invoke/ainvoke` and `kickoff/kickoff_async`.
- Tenant-scoped trace storage, hashed API credentials and viewer/operator/admin RBAC.
- Tenant-scoped SSE telemetry stream and configurable failed-trace webhook notifications.
- Signed webhook payloads with stable event IDs, bounded retries and delivery timeouts.
- Docker Compose, Alembic migrations, tests, dependency audit and GitHub Actions CI.

## Quick start

1. Copy `.env.example` to `.env` and set a unique `API_KEY` (at least 32 characters).
2. Run `docker compose up --build`.
3. Open http://localhost:5173 and enter the platform API key.
4. API docs: http://localhost:8000/docs.
5. Read [setup guide](docs/SETUP_GUIDE.md), [API reference](docs/API.md) and [advanced features](docs/ADVANCED_FEATURES.md).

## Architecture

```mermaid
flowchart LR
  A[LangGraph / CrewAI / OTLP agents] --> B[FastAPI ingestion]
  B --> C[Tenant auth and RBAC]
  C --> D[(PostgreSQL)]
  D --> E[Deterministic and LLM evaluators]
  B --> F[SSE event hub and webhook alerts]
  G[React dashboard] --> B
```

## Evaluation

The existing deterministic rule fixture has 18 expected decisions and passes 18/18. This measures implementation consistency for those simple rules, not semantic answer quality. The LLM judge has a four-example starter benchmark; it must be expanded and human-labelled for a meaningful quality estimate. Run from `backend/`:

```bash
python scripts/benchmark_llm_judge.py --dataset tests/fixtures/judge_benchmark.json
```

Benchmark output includes dataset SHA-256, case count, accuracy and mean score. Results vary by provider/model and are not reported as passed unless the benchmark is run with a configured provider.

## Configuration

See `.env.example`. The judge and webhook are optional. Set `ALERT_WEBHOOK_SECRET` to enable HMAC-SHA256 signatures. Framework wrappers send telemetry only when `AGENTOPS_ENDPOINT` and `AGENTOPS_API_KEY` are set in the agent application.

## Security and limitations

Tenant credentials are stored as SHA-256 hashes and raw keys are returned only once. The bootstrap `API_KEY` is a platform administrator secret. Viewer/operator/admin roles scope trace reads, evaluation and credential administration by tenant. Do not expose the bootstrap key to tenant applications.

LangGraph/CrewAI wrappers instrument top-level calls and nested decorated calls; they do not automatically intercept every internal tool/model event or infer token/cost values. The LLM judge is probabilistic and sends the selected prompt/output/reference to the configured provider. The starter benchmark is too small for production quality claims.

SSE events remain process-local and require Redis pub/sub for multiple workers/replicas. Webhook delivery now signs payloads when a secret is configured and retries transient network, HTTP 429 and HTTP 5xx failures up to three attempts. Delivery remains best-effort and is not durable across process crashes; alert queues, escalation policies and distributed rate limiting are not included. Production deployments still need TLS, managed secrets, backups, audit retention, monitoring and operational runbooks.

## License

MIT. See [LICENSE](LICENSE).
