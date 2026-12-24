# API reference

Base URL: `http://localhost:8000/api/v1`. All trace, evaluation and metrics endpoints require `X-API-Key: <API_KEY>`.

- `GET /health`: public liveness check.
- `POST /traces`: create a trace. Required: unique `trace_id`, `agent_name`; optional status, input/output data, duration, token counts, cost and error. Duplicate external `trace_id` or storage `id` returns 409.
- `GET /traces`: list newest traces; supports limit (1–200), offset, agent_name and status filters.
- `GET /traces/{trace_id}`: fetch by the external `trace_id` supplied during ingestion (not the internal storage ID).
- `POST /traces/{trace_id}/evaluate`: persist deterministic execution-success, non-empty-output and cost-budget evaluations. Repeated calls replace the current result set; they do not accumulate duplicate rows.
- `GET /metrics`: aggregate counts, success rate, latency, cost, tokens and per-agent runs.

Errors: 400 malformed Content-Length; 401 missing/invalid API key; 404 unknown trace; 409 duplicate trace ID; 413 request too large; 422 validation failure; 429 rate limit exceeded (includes Retry-After).

Request bodies are capped before JSON parsing, including streamed/chunked bodies. The rate limiter is bounded in memory and is per process; for multiple API workers/instances, enforce a shared limit at an API gateway or use a shared Redis limiter. Do not trust client-supplied forwarding headers for identity unless a trusted proxy is configured.
