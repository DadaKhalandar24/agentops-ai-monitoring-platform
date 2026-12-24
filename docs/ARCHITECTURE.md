# Architecture

An instrumented agent posts a normalized JSON trace to the FastAPI ingestion API using `X-API-Key`. Pydantic validates payloads, SQLAlchemy persists metadata in PostgreSQL (Compose) or SQLite (local tests), and deterministic evaluators record execution success, non-empty output and baseline cost-budget results. The React dashboard reads trace and metrics endpoints.

Native OTLP ingestion and framework auto-instrumentation are planned, not implemented. The initial release uses one shared API key and an in-memory per-process rate limiter. Production deployments should add TLS, managed secrets, durable shared rate limiting, retention controls and tenant isolation.
