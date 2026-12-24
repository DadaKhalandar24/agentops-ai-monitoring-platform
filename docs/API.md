# API reference

Base URL: `http://localhost:8000/api/v1`. Protected routes require `X-API-Key: <API_KEY>`.

- `GET /health`: public liveness check.
- `POST /traces`: create a trace. Required: `trace_id`, `agent_name`; optional status, input/output data, duration, token counts, cost and error.
- `GET /traces`: list newest traces; supports limit, offset, agent_name and status filters.
- `GET /traces/{trace_id}`: fetch one trace.
- `POST /traces/{trace_id}/evaluate`: persist execution-success, non-empty-output and cost-budget evaluations.
- `GET /metrics`: aggregate counts, success rate, latency, cost, tokens and per-agent runs.

Errors: 401 missing/invalid API key; 404 unknown trace; 409 duplicate trace ID; 413 request too large; 422 validation failure; 429 rate limit exceeded.
