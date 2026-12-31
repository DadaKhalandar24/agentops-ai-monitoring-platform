# Architecture

## Components and data flow

1. An instrumented agent or OpenTelemetry SDK exports OTLP/HTTP JSON to `POST /v1/traces`.
2. FastAPI authenticates the `X-API-Key`, applies request-size/rate guards and validates the OTLP envelope.
3. The OTLP adapter maps each span to an AgentOps record. Trace ID, span ID and parent span ID are retained; the unique external key is `<trace-id>:<span-id>`.
4. SQLAlchemy persists spans and evaluation results in PostgreSQL (Docker Compose) or SQLite (local development/tests). Alembic manages schema changes.
5. Deterministic evaluators calculate execution-success, non-empty-output and cost-budget decisions. Results and explanations are persisted.
6. The React dashboard reads aggregate metrics and the latest trace page, groups OTLP spans by trace ID, and renders parent-child relationships.

## Main modules

- `backend/app/api/otlp.py`: OTLP/HTTP JSON endpoint and idempotent span persistence.
- `backend/app/services/otlp.py`: OTLP identifiers, attributes, timestamps, status and GenAI usage mapping.
- `backend/app/api/routes.py`: normalized trace CRUD, metrics and evaluation routes.
- `backend/app/services/evaluators.py`: deterministic baseline evaluator functions.
- `backend/app/middleware.py`: request body limits and in-memory rate limiting.
- `backend/app/models/`: SQLAlchemy persistence models.
- `frontend/src/App.tsx`: dashboard, trace grouping and span-tree rendering.

## Trust boundaries and controls

The API key protects ingestion and data-read endpoints. Request size is bounded before body parsing, and rate limiting is applied in-process. CORS origins are configurable. Production startup rejects placeholder API keys and wildcard CORS.

These controls are a baseline, not a complete enterprise security boundary. Deploy behind TLS and a trusted reverse proxy, use managed secrets, restrict database/network access, and add shared rate limiting and tenant-aware authorization before exposing the service to multiple customers. Treat prompts, model output and tool arguments in telemetry as potentially sensitive data.

## Persistence and idempotency

Each OTLP span is stored as a separate AgentOps trace record with a composite external identifier `traceId:spanId`. Repeated exports are acknowledged without duplicating an already stored span. Evaluations are replaced per trace/evaluator so repeated evaluation requests return the current deterministic result set.

## Evaluation design

The initial evaluators are deterministic and provider-independent:
- execution_success: completed status and no recorded error;
- output_nonempty: recursively detects meaningful output content;
- cost_budget: compares cost against a fixed $0.10 baseline threshold.

The small checked-in fixture covers six scenarios and 18 rule decisions. It validates implementation consistency only; it is not a statistically representative benchmark of agent quality.

## Operational limitations

OTLP/gRPC, framework-specific auto-instrumentation, live streaming, alerting, scheduled retention, shared rate limiting, tenant isolation and model-based quality evaluation are not implemented. The dashboard fetches only the newest 30 records, so a trace with more spans may be incomplete in the visualization. The OTLP GenAI attribute mapping is best-effort because the semantic conventions continue to evolve.
