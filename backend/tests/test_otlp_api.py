from fastapi.testclient import TestClient

from app.main import app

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


def test_otlp_ingestion_requires_api_key():
    with TestClient(app) as client:
        response = client.post("/v1/traces", json=otlp_payload())
    assert response.status_code == 401


def test_otlp_ingestion_persists_span_and_metrics():
    with TestClient(app) as client:
        response = client.post("/v1/traces", json=otlp_payload(), headers=API_KEY)
        assert response.status_code == 200
        assert response.json()["acceptedSpans"] == 1
        trace = client.get(
            "/api/v1/traces/0123456789abcdef0123456789abcdef:0123456789abcdef",
            headers=API_KEY,
        )
        assert trace.status_code == 200
        assert trace.json()["agent_name"] == "worker-agent"
        assert trace.json()["duration_ms"] == 250.0
        assert trace.json()["tokens_in"] == 11


def test_otlp_retry_is_idempotent():
    with TestClient(app) as client:
        first = client.post("/v1/traces", json=otlp_payload(), headers=API_KEY)
        second = client.post("/v1/traces", json=otlp_payload(), headers=API_KEY)
        assert first.status_code == second.status_code == 200
        assert client.get("/api/v1/traces?limit=10", headers=API_KEY).json().__len__() == 1


def test_otlp_invalid_payload_returns_400():
    with TestClient(app) as client:
        response = client.post("/v1/traces", json={"resourceSpans": "invalid"}, headers=API_KEY)
    assert response.status_code == 400
