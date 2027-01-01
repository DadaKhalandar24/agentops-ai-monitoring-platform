from app.services.security import hash_api_key, issue_api_key


def test_admin_can_create_tenant_and_issue_scoped_credential(client):
    headers = {"X-API-Key": "test-secret"}
    created = client.post("/api/v1/admin/tenants", json={"name": "acme"}, headers=headers)
    assert created.status_code == 201
    tenant_id = created.json()["tenant_id"]
    issued = client.post(f"/api/v1/admin/tenants/{tenant_id}/credentials",
                         json={"label": "acme-operator", "role": "operator"}, headers=headers)
    assert issued.status_code == 201
    key = issued.json()["api_key"]
    assert key.startswith("aops_")
    assert len(hash_api_key(key)) == 64
    assert issued.json()["role"] == "operator"


def test_tenant_trace_isolation_and_role_enforcement(client):
    from app.db.session import SessionLocal
    from app.models.tenant import Tenant, ApiCredential
    from app.services.security import new_id

    raw = issue_api_key()
    tenant_id = new_id()
    with SessionLocal() as db:
        db.add(Tenant(id=tenant_id, name="isolated"))
        db.add(ApiCredential(id=new_id(), tenant_id=tenant_id, key_hash=hash_api_key(raw),
                             role="viewer", label="read-only"))
        db.commit()
    master = {"X-API-Key": "test-secret"}
    payload = {"trace_id": "master-only", "agent_name": "agent", "status": "completed",
               "output_data": {"answer": "ok"}}
    assert client.post("/api/v1/traces", json=payload, headers=master).status_code == 201
    viewer = {"X-API-Key": raw}
    assert client.get("/api/v1/traces/master-only", headers=viewer).status_code == 404
    assert client.post("/api/v1/admin/tenants", json={"name": "blocked"}, headers=viewer).status_code == 403
    assert client.get("/api/v1/metrics", headers=viewer).json()["total_traces"] == 0
    assert client.post("/api/v1/traces", json={"trace_id": "viewer-write", "agent_name": "a"},
                       headers=viewer).status_code == 403


def test_judge_endpoint_is_disabled_without_provider(client):
    from app.core.config import settings
    old_key, old_url = settings.judge_api_key, settings.judge_base_url
    settings.judge_api_key = None
    settings.judge_base_url = None
    try:
        created = client.post("/api/v1/traces", json={
            "trace_id": "judge-disabled", "agent_name": "agent", "output_data": {"answer": "hi"}
        }, headers={"X-API-Key": "test-secret"})
        assert created.status_code == 201
        response = client.post("/api/v1/traces/judge-disabled/judge", json={},
                               headers={"X-API-Key": "test-secret"})
        assert response.status_code == 503
    finally:
        settings.judge_api_key, settings.judge_base_url = old_key, old_url


def test_llm_judge_parses_and_validates_structured_provider_response(monkeypatch):
    import asyncio
    import json
    from app.core.config import settings
    from app.services.llm_judge import judge_output

    class Response:
        def raise_for_status(self):
            return None
        def json(self):
            return {"choices": [{"message": {"content": json.dumps({
                "score": 0.9, "passed": True, "rationale": "Matches the reference.",
                "rubric": {"correctness": 1, "relevance": 0.8, "completeness": 0.9}
            })}}]}

    class Client:
        def __init__(self, **kwargs):
            self.kwargs = kwargs
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            return None
        async def post(self, url, **kwargs):
            assert url.endswith("/chat/completions")
            assert kwargs["json"]["temperature"] == 0
            return Response()

    old = (settings.judge_api_key, settings.judge_base_url, settings.judge_model)
    settings.judge_api_key, settings.judge_base_url, settings.judge_model = "test", "https://judge.invalid/v1", "test-model"
    monkeypatch.setattr("app.services.llm_judge.httpx.AsyncClient", Client)
    try:
        result = asyncio.run(judge_output({"q": "2+2"}, {"a": "4"}, "4"))
        assert result.score == 0.9 and result.passed is True
        assert result.rubric["correctness"] == 1
        assert result.model == "test-model"
    finally:
        settings.judge_api_key, settings.judge_base_url, settings.judge_model = old


def test_judge_endpoint_persists_result(client, monkeypatch):
    from types import SimpleNamespace
    from app.db.session import SessionLocal
    from app.models.evaluation import Evaluation

    async def fake_judge(*args):
        return SimpleNamespace(score=0.95, passed=True, rationale="Grounded answer.",
                               rubric={"correctness": 1.0, "relevance": 0.9, "completeness": 0.9},
                               model="test-model")

    monkeypatch.setattr("app.api.advanced.judge_output", fake_judge)
    headers = {"X-API-Key": "test-secret"}
    created = client.post("/api/v1/traces", json={
        "trace_id": "judge-store", "agent_name": "agent", "input_data": {"q": "2+2"},
        "output_data": {"a": "4"}
    }, headers=headers)
    assert created.status_code == 201
    response = client.post("/api/v1/traces/judge-store/judge", json={}, headers=headers)
    assert response.status_code == 200
    assert response.json()["model"] == "test-model"
    with SessionLocal() as db:
        stored = db.query(Evaluation).filter(Evaluation.evaluator == "llm_judge").one()
        assert stored.score == 0.95 and stored.passed is True


def test_failed_trace_is_published_to_tenant_event_hub():
    import asyncio
    from app.services.events import event_hub

    async def receive():
        generator = event_hub.subscribe("tenant-test")
        task = asyncio.create_task(generator.__anext__())
        await asyncio.sleep(0)
        event_hub.publish("tenant-test", {"type": "trace.failed", "trace_id": "failure-1"})
        result = await asyncio.wait_for(task, timeout=1)
        await generator.aclose()
        return result

    assert '"trace_id":"failure-1"' in asyncio.run(receive())


def test_alert_threshold_schedules_webhook(client, monkeypatch):
    import json
    from app.core.config import settings

    sent = []
    class Response:
        def raise_for_status(self):
            return None
    monkeypatch.setattr("app.api.routes.httpx.post",
                        lambda url, **kwargs: (sent.append((url, json.loads(kwargs["content"]), kwargs["headers"])) or Response()))
    old = (settings.alert_webhook_url, settings.alert_webhook_secret,
           settings.alert_latency_ms, settings.alert_cost_usd)
    settings.alert_webhook_url = "https://alerts.invalid/hook"
    settings.alert_webhook_secret = "test-webhook-secret"
    settings.alert_latency_ms = 10
    settings.alert_cost_usd = None
    try:
        response = client.post("/api/v1/traces", json={
            "trace_id": "slow-run", "agent_name": "agent", "status": "completed", "duration_ms": 25
        }, headers={"X-API-Key": "test-secret"})
        assert response.status_code == 201
        assert len(sent) == 1
        assert sent[0][1]["type"] == "trace.alert"
        assert "latency_threshold" in sent[0][1]["reasons"]
        assert sent[0][1]["event_id"] == sent[0][2]["X-AgentOps-Event-ID"]
        assert sent[0][2]["X-AgentOps-Signature"].startswith("sha256=")
    finally:
        settings.alert_webhook_url, settings.alert_webhook_secret, settings.alert_latency_ms, settings.alert_cost_usd = old


def test_framework_instrumentation_preserves_return_exception_and_parent_context(monkeypatch):
    import httpx
    from app.integrations.instrumentation import instrument_callable

    captured = []
    monkeypatch.setenv("AGENTOPS_ENDPOINT", "http://localhost:8000")
    monkeypatch.setenv("AGENTOPS_API_KEY", "test")
    monkeypatch.setattr(httpx, "post", lambda url, **kwargs: captured.append(kwargs["json"]))

    @instrument_callable("child", "langgraph")
    def child():
        return "ok"

    @instrument_callable("parent", "crewai")
    def parent():
        return child()

    assert parent() == "ok"
    assert len(captured) == 2
    child_span, parent_span = captured
    assert child_span["input_data"]["trace_id"] == parent_span["input_data"]["trace_id"]
    assert parent_span["input_data"]["parent_span_id"] is None
    assert child_span["input_data"]["parent_span_id"] == parent_span["input_data"]["span_id"]
    assert child_span["metadata"]["framework"] == "langgraph"
    assert parent_span["metadata"]["framework"] == "crewai"

    @instrument_callable("unit-error")
    def fail():
        raise ValueError("expected")

    try:
        fail()
    except ValueError as exc:
        assert str(exc) == "expected"
    else:
        raise AssertionError("wrapped exception must propagate")


def test_same_external_and_storage_ids_are_isolated_between_tenants(client):
    master = {"X-API-Key": "test-secret"}
    tenant = client.post("/api/v1/admin/tenants", json={"name": "tenant-two"}, headers=master).json()
    credential = client.post(
        f"/api/v1/admin/tenants/{tenant['tenant_id']}/credentials",
        json={"label": "operator", "role": "operator"}, headers=master,
    ).json()
    tenant_headers = {"X-API-Key": credential["api_key"]}
    first = client.post("/api/v1/traces", json={
        "id": "shared-storage-id", "trace_id": "shared-external-id",
        "agent_name": "default-agent", "output_data": {"answer": "first"}
    }, headers=master)
    second = client.post("/api/v1/traces", json={
        "id": "shared-storage-id", "trace_id": "shared-external-id",
        "agent_name": "tenant-agent", "output_data": {"answer": "second"}
    }, headers=tenant_headers)
    assert first.status_code == second.status_code == 201
    assert client.get("/api/v1/traces/shared-external-id", headers=master).json()["agent_name"] == "default-agent"
    assert client.get("/api/v1/traces/shared-external-id", headers=tenant_headers).json()["agent_name"] == "tenant-agent"


def test_deterministic_evaluation_preserves_saved_llm_judge_result(client, monkeypatch):
    from app.services.llm_judge import JudgeResult

    async def fake_judge(*args):
        return JudgeResult(0.9, True, "Good", {"correctness": 1, "relevance": 0.9, "completeness": 0.8}, "test-model")

    monkeypatch.setattr("app.api.advanced.judge_output", fake_judge)
    headers = {"X-API-Key": "test-secret"}
    client.post("/api/v1/traces", json={
        "trace_id": "judge-retained", "agent_name": "agent", "output_data": {"answer": "yes"}
    }, headers=headers)
    assert client.post("/api/v1/traces/judge-retained/judge", json={}, headers=headers).status_code == 200
    result = client.post("/api/v1/traces/judge-retained/evaluate", headers=headers)
    assert result.status_code == 200
    assert {item["evaluator"] for item in result.json()} == {
        "execution_success", "output_nonempty", "cost_budget", "llm_judge"
    }
