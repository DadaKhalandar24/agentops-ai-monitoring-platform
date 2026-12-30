API_KEY = {"X-API-Key": "test-secret"}


def otlp_payload():
    return {
        "resourceSpans": [{
            "resource": {"attributes": [
                {"key": "service.name", "value": {"stringValue": "worker-agent"}}
            ]},
            "scopeSpans": [{"spans": [{
                "traceId": "0123456789abcdef0123456789abcdef",
                "spanId": "0123456789abcdef",
                "name": "invoke_agent",
                "startTimeUnixNano": "1000000000",
                "endTimeUnixNano": "1250000000",
                "attributes": [
                    {"key": "gen_ai.usage.input_tokens", "value": {"intValue": "11"}},
                    {"key": "gen_ai.usage.output_tokens", "value": {"intValue": "7"}},
                ],
                "status": {"code": 1},
            }]}],
        }]
    }


def test_otlp_ingestion_requires_api_key(client):
    response = client.post("/v1/traces", json=otlp_payload())
    assert response.status_code == 401


def test_otlp_ingestion_persists_span_and_metrics(client):
    response = client.post("/v1/traces", json=otlp_payload(), headers=API_KEY)
    assert response.status_code == 200
    assert response.json() == {}
    trace = client.get(
        "/api/v1/traces/0123456789abcdef0123456789abcdef:0123456789abcdef",
        headers=API_KEY,
    )
    assert trace.status_code == 200
    assert trace.json()["agent_name"] == "worker-agent"
    assert trace.json()["duration_ms"] == 250.0
    assert trace.json()["tokens_in"] == 11


def test_otlp_retry_is_idempotent(client):
    first = client.post("/v1/traces", json=otlp_payload(), headers=API_KEY)
    second = client.post("/v1/traces", json=otlp_payload(), headers=API_KEY)
    assert first.status_code == second.status_code == 200
    traces = client.get("/api/v1/traces?limit=10", headers=API_KEY).json()
    assert len(traces) == 1


def test_otlp_invalid_payload_returns_400(client):
    response = client.post(
        "/v1/traces", json={"resourceSpans": "invalid"}, headers=API_KEY
    )
    assert response.status_code == 400

def test_otlp_ingestion_is_rate_limited(client):
    from app.main import app
    from app.middleware import RequestGuardMiddleware

    client.get("/api/v1/health")  # Build the ASGI middleware stack.
    stack = app.middleware_stack
    guard = None
    while stack is not None:
        if isinstance(stack, RequestGuardMiddleware):
            guard = stack
            break
        stack = getattr(stack, "app", None)
    assert guard is not None

    previous_limit = guard.rate_limit
    guard.clients.clear()
    guard.rate_limit = 1
    try:
        first = client.post("/v1/traces", json=otlp_payload(), headers=API_KEY)
        second = client.post("/v1/traces", json=otlp_payload(), headers=API_KEY)
        assert first.status_code == 200
        assert second.status_code == 429
        assert int(second.headers["Retry-After"]) > 0
    finally:
        guard.rate_limit = previous_limit
        guard.clients.clear()


def test_otlp_standard_base64_payload_returns_standard_success_response(client):
    payload = otlp_payload()
    span = payload["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
    span["traceId"] = "ASNFZ4mrze8BI0VniavN7w=="
    span["spanId"] = "ASNFZ4mrze8="
    response = client.post("/v1/traces", json=payload, headers=API_KEY)
    assert response.status_code == 200
    assert response.json() == {}
    trace = client.get(
        "/api/v1/traces/0123456789abcdef0123456789abcdef:0123456789abcdef",
        headers=API_KEY,
    )
    assert trace.status_code == 200
