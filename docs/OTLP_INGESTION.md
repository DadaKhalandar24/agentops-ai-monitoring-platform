# OTLP/HTTP JSON ingestion

AgentOps accepts the OpenTelemetry Protocol (OTLP) JSON representation of `ExportTraceServiceRequest` at `POST /v1/traces`. It does not require a vendor SDK or paid model API.

## Authentication

Send `Content-Type: application/json` and `X-API-Key: <your API key>`.

## Exporter configuration

Configure an OTLP/HTTP exporter base endpoint of `http://localhost:8000`, JSON encoding, and the `X-API-Key` header. SDKs that append `/v1/traces` automatically should use the base endpoint only.

## Mapping

Each OTLP span becomes one AgentOps span record. The external key is `<traceId>:<spanId>` so multiple spans in one distributed trace remain distinct under the current unique-key schema. The original trace ID, span ID, parent span ID, resource attributes and span attributes are retained.

- `service.name` and `gen_ai.agent.name` identify the agent.
- `gen_ai.usage.input_tokens` / `gen_ai.usage.output_tokens` populate token totals.
- `agentops.cost.usd` (or `gen_ai.cost.usd`) populates cost.
- OTLP status code 2 marks a failed span; exception event messages are retained.
- Nanosecond timestamps are converted to milliseconds.

A successful full export returns `{}` (an empty `ExportTraceServiceResponse`); the `partialSuccess` field is omitted when no spans are rejected.\n\nGenAI semantic conventions are evolving. Provider and GenAI attributes are optional mappings, not a frozen compatibility guarantee. This adapter supports OTLP/HTTP JSON, not OTLP/gRPC.
