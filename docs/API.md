# API reference

Base URL for normalized endpoints: `http://localhost:8000/api/v1`. All endpoints below require `X-API-Key: <API_KEY>` except the public health check. OTLP ingestion is mounted at the root path `/v1/traces`.

## Endpoints

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/health` | No | Public liveness check |
| POST | `/traces` | Yes | Create a normalized AgentOps trace |
| GET | `/traces` | Yes | List traces; supports `limit` (1–200), `offset` (0+), `agent_name` and `status` filters |
| GET | `/traces/{trace_id}` | Yes | Fetch by the external trace ID supplied during ingestion |
| POST | `/traces/{trace_id}/evaluate` | Yes | Persist deterministic evaluation results; repeated calls replace the current result set |
| GET | `/metrics` | Yes | Aggregate run counts, success rate, latency, cost, tokens and per-agent counts |
| POST | `/v1/traces` | Yes | Accept OTLP/HTTP JSON `ExportTraceServiceRequest` payloads |

## Normalized trace example

```http
POST /api/v1/traces
Content-Type: application/json
X-API-Key: <API_KEY>
```

```json
{
  "trace_id": "demo-001",
  "agent_name": "support-agent",
  "status": "completed",
  "input_data": {"question": "How do I reset my password?"},
  "output_data": {"answer": "Use the account recovery page."},
  "duration_ms": 125,
  "tokens_in": 18,
  "tokens_out": 12,
  "cost_usd": 0.001
}
```

The external `trace_id` must be unique. Duplicate external IDs or storage IDs return HTTP 409. Numeric fields are validated as non-negative and bounded.

## OTLP/HTTP JSON ingestion

Send an OTLP JSON `ExportTraceServiceRequest` to `POST /v1/traces` (not under `/api/v1`) with `Content-Type: application/json` and `X-API-Key`.

- Standard OTLP protobuf-JSON Base64 `traceId`, `spanId` and `parentSpanId` fields are decoded to lowercase hexadecimal internally. Legacy hexadecimal IDs from the early preview are also accepted.
- Each span is stored with the external key `<traceId>:<spanId>`, preserving multiple spans in one distributed trace.
- `service.name` / `gen_ai.agent.name`, token usage, duration, error status, exception message and cost attributes are mapped where available.
- A successful full export returns an empty JSON object (`{}`), matching `ExportTraceServiceResponse`. Repeated exporter deliveries are idempotently acknowledged.
- The dashboard groups spans by trace ID and uses parent span IDs to display a tree. It currently requests only the latest 30 records; use list pagination to retrieve further pages through the API.

See [OTLP ingestion guide](OTLP_INGESTION.md) for exporter configuration and attribute mapping.

## Errors and safeguards

- 400: malformed content length or unsupported/malformed OTLP payload.
- 401: missing or invalid API key.
- 404: unknown trace.
- 409: duplicate normalized trace ID/storage ID.
- 413: request body exceeds configured maximum.
- 422: normalized payload validation failure.
- 429: rate limit exceeded; response includes `Retry-After`.

Request bodies are capped before JSON parsing, including streamed/chunked bodies. The rate limiter is bounded in memory and per process; for multiple API workers/instances, enforce a shared limit at an API gateway or use a shared Redis limiter. Do not trust client-supplied forwarding headers for identity unless a trusted proxy is configured.
