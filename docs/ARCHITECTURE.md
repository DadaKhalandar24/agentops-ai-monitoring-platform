# Architecture

## Components

- **API:** FastAPI validates normalized traces and OTLP/HTTP JSON.
- **Identity:** bootstrap platform key plus tenant-scoped hashed API credentials and role checks.
- **Persistence:** SQLAlchemy models and Alembic migrations for tenants, credentials, traces and evaluations.
- **Evaluation:** deterministic rules plus optional OpenAI-compatible LLM judge.
- **Instrumentation:** wrappers for LangGraph-compatible graph and CrewAI-compatible crew entry points.
- **Events:** tenant-scoped in-process SSE fanout; optional failed-trace webhook.
- **Frontend:** React dashboard, trace tree and authenticated SSE client.

## Tenant isolation

Each trace stores a non-null tenant ID. API credentials are looked up by SHA-256 hash and carry a tenant ID and role. Every trace detail/list/metric/evaluation/OTLP operation filters on the authenticated tenant. The platform bootstrap key is the only platform-level administrator. Tenant admins can issue and revoke credentials only inside their tenant.

## Event flow

A successful trace insert publishes a tenant event. Failed traces additionally publish a failure event and schedule an optional webhook delivery as a background task. Webhook failure is logged and does not roll back ingestion. The in-memory event hub is single-process only; horizontal deployments must use Redis pub/sub.

## Evaluation flow

Deterministic evaluators remain available without an external provider. The optional LLM judge sends a bounded input/output/reference payload to an OpenAI-compatible endpoint, requests JSON rubric scores and validates all scores. The benchmark runner prints the dataset digest and observed accuracy; model results are probabilistic and provider/model/version must be recorded with each benchmark run.

## Framework wrappers

The LangGraph wrapper decorates `invoke` and `ainvoke`; the CrewAI wrapper decorates `kickoff` and `kickoff_async`. Context variables maintain trace and parent span IDs across nested decorated calls. Delivery is best-effort. Automatic internal callback capture and token/cost attribution are not implemented.

## Production notes

Use TLS, a secret manager, a shared rate limiter, Redis event fanout, database backups, request/retention controls and alert webhook authentication. Never give the platform bootstrap key to tenant clients.
