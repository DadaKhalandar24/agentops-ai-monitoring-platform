# Advanced AgentOps capabilities

## LLM-as-a-judge

The optional judge uses an OpenAI-compatible Chat Completions endpoint and requests JSON scores for correctness, relevance and completeness. Configure `JUDGE_BASE_URL`, `JUDGE_API_KEY` and `JUDGE_MODEL`. Calls have a 20-second timeout, bounded input size and strict score validation. Results are persisted as the current `llm_judge` evaluation for the trace. The provider receives the selected trace input/output and optional reference; do not send regulated or confidential data unless your provider agreement permits it. A model judge is probabilistic and must not be treated as ground truth.

Run the labelled benchmark from `backend/` with `python scripts/benchmark_llm_judge.py --dataset tests/fixtures/judge_benchmark.json`. The script reports model name, dataset SHA-256, accuracy and mean score. The included four-case dataset is a smoke benchmark, not a statistically meaningful validation set; expand it with domain-specific human-labelled examples before relying on scores.

## Framework instrumentation

`app.integrations.instrumentation.instrument_langgraph(graph)` wraps `invoke` and `ainvoke`; `instrument_crewai(crew)` wraps `kickoff` and `kickoff_async`. The helpers intentionally avoid hard dependencies on either framework. Set `AGENTOPS_ENDPOINT` to the API base URL and `AGENTOPS_API_KEY` in the agent process. Nested decorated calls retain trace and parent span IDs. Instrumentation is best-effort and must not interrupt agent execution. It captures execution boundaries and output summaries; provider-specific token/cost metadata requires explicit instrumentation by the calling application.

## Tenants and RBAC

The bootstrap `API_KEY` is a platform administrator credential. Use `POST /api/v1/admin/tenants` to create a tenant and `POST /api/v1/admin/tenants/{tenant_id}/credentials` to issue a credential with `viewer`, `operator` or `admin` role. Raw credentials are returned once; only SHA-256 hashes are stored. Revoke a credential with `DELETE /api/v1/admin/credentials/{credential_id}`. Viewer credentials can read their tenant's traces/metrics; operators can ingest telemetry, run deterministic checks and request LLM judging; tenant admins can issue/revoke credentials only inside their own tenant. The platform bootstrap key remains privileged.

## Real-time monitoring and alerts

`GET /api/v1/events` streams tenant-scoped Server-Sent Events and requires the standard `X-API-Key` header. Trace creation emits `trace.created`; failures and configured latency/cost threshold breaches emit `trace.alert`. Set `ALERT_WEBHOOK_URL` to deliver alert JSON. `ALERT_LATENCY_MS` and `ALERT_COST_USD` are optional thresholds. Delivery is best-effort and uses a three-second request timeout with up to three attempts for network errors, HTTP 429 and HTTP 5xx responses. Non-retryable HTTP 4xx responses are logged and not retried.

Set `ALERT_WEBHOOK_SECRET` to enable HMAC-SHA256 signing. The receiver gets:
- `X-AgentOps-Event-ID`: stable ID for deduplication across delivery attempts.
- `X-AgentOps-Timestamp`: Unix timestamp in seconds.
- `X-AgentOps-Signature`: `sha256={hex_digest}`, calculated over `{timestamp}.{raw_request_body}` using the configured secret.

Receivers should verify the signature with a constant-time comparison, reject stale timestamps (for example, older than five minutes), and deduplicate event IDs. The secret is optional for backwards compatibility; configure it in production.

The in-process event hub is suitable for a single API worker. Multi-worker or multi-instance deployments must replace it with Redis pub/sub or another shared event broker. Webhook delivery is not durable across process crashes and does not include a persistent queue or escalation policy.

## Operational boundaries

The LLM judge is optional and provider-dependent. The starter benchmark is intentionally small and must not be presented as production-grade model validation. Framework wrappers do not automatically capture every internal model/tool event, token usage or cost. Tenant authorization is enforced in application queries, but the deployment still needs TLS, secret rotation, backups, audit retention and security review before handling sensitive production data.
