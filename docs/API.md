# API reference

Base URL: `http://localhost:8000/api/v1`. All trace, evaluation and metrics endpoints require `X-API-Key: <API_KEY>`.

- `GET /health`: public liveness check.
- `POST /traces`: create a normalized AgentOps trace. Required: unique `trace_id`, `agent_name`; optional status, input/output data, duration, token counts, cost and error. Duplicate external `trace_id` or storage `id` returns 409.
- `GET /traces`: list newest traces; supports limit (1–200), offset, agent_name and status filters.
- `GET /traces/{trace_id}`: fetch by the external `trace_id` supplied during ingestion.
- `POST /traces/{trace_id}/evaluate`: persist deterministic execution-success, non-empty-output and cost-budget evaluations. Repeated calls replace the current result set.
- `GET /metrics`: aggregate counts, success rate, latency, cost, tokens and per-agent runs.

## Native OpenTelemetry ingestion

- `POST /v1/traces` (root path, not under `/api/v1`): accepts OTLP/HTTP JSON `ExportTraceServiceRequest` bodies. Requires `Content-Type: application/json` and `X-API-Key`.
- Standard OTLP protobuf JSON Base64 `traceId`, `spanId` and `parentSpanId` fields are decoded and normalized to lowercase hexadecimal internally. Legacy hexadecimal IDs from the early preview are also accepted.\n- Each span is stored with the external key `<traceId>:<spanId>`, preserving multiple spans within one trace.
- Token counts, duration, agent/service name, error status, exception message and cost attributes are mapped where available.
- A successful full export returns an empty JSON object (`{}`), matching `ExportTraceServiceResponse`; rejected payloads return an HTTP error. Repeated exporter deliveries are idempotently acknowledged. See [OTLP ingestion guide](OTLP_INGESTION.md) for the mapping and exporter setup.

Errors: 400 malformed Content-Length or OTLP payload; 401 missing/invalid API key; 404 unknown trace; 409 duplicate normalized trace ID; 413 request too large; 422 validation failure; 429 rate limit exceeded (includes Retry-After).

Request bodies are capped before JSON parsing, including streamed/chunked bodies. The rate limiter is bounded in memory and per process; for multiple API workers/instances, enforce a shared limit at an API gateway or use a shared Redis limiter. Do not trust client-supplied forwarding headers for identity unless a trusted proxy is configured.
