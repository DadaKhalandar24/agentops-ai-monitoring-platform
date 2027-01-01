import hashlib
import hmac
import json

import httpx

from app.api.routes import _deliver_alert


def test_webhook_retries_transient_failure_and_signs_payload(monkeypatch):
    calls = []
    statuses = [503, 200]

    class Response:
        def __init__(self, status_code):
            self.status_code = status_code

        def raise_for_status(self):
            if self.status_code >= 400:
                request = httpx.Request("POST", "https://hooks.example.test/agentops")
                response = httpx.Response(self.status_code, request=request)
                raise httpx.HTTPStatusError("temporary failure", request=request, response=response)

    monkeypatch.setattr("app.api.routes.time.sleep", lambda _delay: None)

    def post(url, **kwargs):
        calls.append((url, kwargs))
        return Response(statuses.pop(0))

    monkeypatch.setattr("app.api.routes.httpx.post", post)
    event = {"type": "trace.alert", "event_id": "event-123", "trace_id": "trace-456"}
    secret = "webhook-secret"

    _deliver_alert("https://hooks.example.test/agentops", event, secret)

    assert len(calls) == 2
    url, request = calls[-1]
    assert url == "https://hooks.example.test/agentops"
    assert request["headers"]["X-AgentOps-Event-ID"] == "event-123"
    timestamp = request["headers"]["X-AgentOps-Timestamp"]
    payload = request["content"]
    expected = hmac.new(
        secret.encode(),
        timestamp.encode("ascii") + b"." + payload,
        hashlib.sha256,
    ).hexdigest()
    assert request["headers"]["X-AgentOps-Signature"] == f"sha256={expected}"
    assert json.loads(payload)["trace_id"] == "trace-456"


def test_webhook_does_not_retry_permanent_client_error(monkeypatch):
    calls = []

    class Response:
        status_code = 400

        def raise_for_status(self):
            request = httpx.Request("POST", "https://hooks.example.test/agentops")
            response = httpx.Response(400, request=request)
            raise httpx.HTTPStatusError("bad request", request=request, response=response)

    monkeypatch.setattr("app.api.routes.time.sleep", lambda _delay: None)
    monkeypatch.setattr(
        "app.api.routes.httpx.post",
        lambda *args, **kwargs: (calls.append(args) or Response()),
    )

    _deliver_alert("https://hooks.example.test/agentops", {"event_id": "event-400"})
    assert len(calls) == 1


def test_webhook_retries_network_errors_and_stops_after_three_attempts(monkeypatch):
    calls = []

    def post(*args, **kwargs):
        calls.append(args)
        raise httpx.ConnectError("connection refused")

    monkeypatch.setattr("app.api.routes.time.sleep", lambda _delay: None)
    monkeypatch.setattr("app.api.routes.httpx.post", post)

    _deliver_alert("https://hooks.example.test/agentops", {"event_id": "event-network"})
    assert len(calls) == 3
