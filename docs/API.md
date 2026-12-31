# API reference

Base URL: `http://localhost:8000/api/v1`. All endpoints require `X-API-Key` except public health. The OTLP receiver is `POST /v1/traces`.

## Endpoints

| Method | Path | Role | Description |
|---|---|---|---|
| GET | `/health` | Public | Liveness check |
| POST | `/traces` | operator+ | Create normalized trace |
| GET | `/traces` | viewer+ | Tenant-scoped list with pagination and filters |
| GET | `/traces/{trace_id}` | viewer+ | Tenant-scoped trace detail |
| POST | `/traces/{trace_id}/evaluate` | operator+ | Deterministic evaluation |
| POST | `/traces/{trace_id}/judge` | operator+ | Optional LLM-as-a-judge; persists current judge result |
| GET | `/metrics` | viewer+ | Tenant-scoped aggregates |
| GET | `/events` | viewer+ | Tenant-scoped Server-Sent Events |
| POST | `/admin/tenants` | Platform admin | Create tenant |
| POST | `/admin/tenants/{tenant_id}/credentials` | Tenant admin / platform admin | Issue role credential |
| DELETE | `/admin/credentials/{credential_id}` | Tenant admin / platform admin | Revoke credential |
| POST | `/v1/traces` | operator+ | OTLP/HTTP JSON ingest |

## Authentication and RBAC

Use `X-API-Key: <key>`. The configured `API_KEY` is the platform bootstrap administrator. It can create tenants and issue tenant credentials. Tenant credentials are generated once, stored as SHA-256 hashes, and returned only at creation.

- `viewer`: read tenant traces and metrics.
- `operator`: viewer permissions plus telemetry ingestion, deterministic evaluations and LLM judge requests.
- `admin`: operator permissions plus issuing/revoking credentials within that tenant.

Create a tenant with `POST /api/v1/admin/tenants` using the platform key and body `{"name":"acme"}`. Issue a credential with `POST /api/v1/admin/tenants/{tenant_id}/credentials` and body `{"label":"dashboard","role":"operator"}`. Store the returned `api_key` securely; it is shown once. Revoke with `DELETE /api/v1/admin/credentials/{credential_id}`. Trace reads, metrics, evaluations and OTLP ingestion are tenant-scoped.

## LLM judge

Configure `JUDGE_BASE_URL`, `JUDGE_API_KEY` and `JUDGE_MODEL`. Call `POST /api/v1/traces/{trace_id}/judge` with optional `input_data`, `output_data` and `expected_reference`. The response includes score, pass decision, rationale and correctness/relevance/completeness rubric scores. The latest judge result is persisted as the `llm_judge` evaluation for that trace. The provider receives this content; review privacy and provider retention before enabling.

Run the reproducible labelled benchmark from `backend/`: `python scripts/benchmark_llm_judge.py --dataset tests/fixtures/judge_benchmark.json`. It prints the configured model, dataset SHA-256, case count, accuracy and mean score. The starter fixture has only four examples and is not statistically representative.

## Framework wrappers

Import `instrument_langgraph(graph)` or `instrument_crewai(crew)` from `app.integrations.instrumentation`. They wrap graph `invoke/ainvoke` and crew `kickoff/kickoff_async`. Set `AGENTOPS_ENDPOINT` to the API base URL and `AGENTOPS_API_KEY` in the agent process. Nested decorated calls retain trace/parent IDs. These wrappers capture execution boundaries, not all internal tool/model events or token/cost attribution.

## Live events and failure alerts

`GET /api/v1/events` streams SSE events with the normal `X-API-Key` header. `trace.created` and `trace.alert` events are emitted only for the authenticated tenant. Configure `ALERT_WEBHOOK_URL` to send alert events to a webhook. Optional `ALERT_LATENCY_MS` and `ALERT_COST_USD` thresholds create alerts when a trace meets or exceeds the configured values; failed traces always trigger an alert. Delivery is best-effort and does not delay or roll back ingestion.

The event hub is process-local. Use Redis pub/sub for multiple API workers/replicas. Webhook retries/signatures are not yet provided.

## OTLP/HTTP JSON

Send an OTLP JSON `ExportTraceServiceRequest` to `POST /v1/traces`. Base64 IDs are decoded to hex; span IDs and parent IDs are retained. Exporter retries are idempotent within a tenant.

## Errors

400 malformed OTLP; 401 invalid credential; 403 insufficient role; 404 missing/foreign-tenant trace; 409 duplicate tenant-scoped trace ID; 413 oversized request; 422 invalid input; 429 rate limited; 502 judge provider failure; 503 judge disabled. Request size is bounded. Rate limiting is per process; use a shared gateway/Redis limiter for multiple workers.
