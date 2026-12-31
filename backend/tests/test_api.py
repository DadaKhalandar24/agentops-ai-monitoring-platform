API_KEY = {"X-API-Key": "test-secret"}


def sample(**overrides):
    data = {
        "trace_id": "trace-1",
        "agent_name": "support-agent",
        "status": "completed",
        "input_data": {"question": "hello"},
        "output_data": {"answer": "hello world"},
        "duration_ms": 120,
        "tokens_in": 10,
        "tokens_out": 20,
        "cost_usd": 0.001,
    }
    data.update(overrides)
    return data


def test_root_and_public_health(client):
    assert client.get("/").json()["service"] == "AgentOps"
    assert client.get("/api/v1/health").json()["status"] == "ok"


def test_trace_requires_api_key(client):
    assert client.post("/api/v1/traces", json=sample()).status_code == 401
    assert client.get("/api/v1/traces").status_code == 401
    assert client.get("/api/v1/metrics").status_code == 401


def test_create_and_get_trace_by_external_trace_id(client):
    created = client.post("/api/v1/traces", json=sample(), headers=API_KEY)
    assert created.status_code == 201
    assert created.json()["trace_id"] == "trace-1"
    fetched = client.get("/api/v1/traces/trace-1", headers=API_KEY)
    assert fetched.status_code == 200
    assert fetched.json()["agent_name"] == "support-agent"


def test_duplicate_external_trace_id_rejected_even_with_different_storage_id(client):
    assert client.post("/api/v1/traces", json=sample(id="storage-a"), headers=API_KEY).status_code == 201
    duplicate = client.post("/api/v1/traces", json=sample(id="storage-b"), headers=API_KEY)
    assert duplicate.status_code == 409


def test_duplicate_storage_id_rejected(client):
    assert client.post("/api/v1/traces", json=sample(id="fixed-id"), headers=API_KEY).status_code == 201
    duplicate = client.post(
        "/api/v1/traces", json=sample(trace_id="another-trace", id="fixed-id"), headers=API_KEY
    )
    assert duplicate.status_code == 409


def test_unknown_trace_returns_404(client):
    assert client.get("/api/v1/traces/missing", headers=API_KEY).status_code == 404
    assert client.post("/api/v1/traces/missing/evaluate", headers=API_KEY).status_code == 404


def test_list_traces_filters_and_pagination(client):
    client.post("/api/v1/traces", json=sample(), headers=API_KEY)
    client.post(
        "/api/v1/traces",
        json=sample(trace_id="trace-2", agent_name="billing-agent", status="failed"),
        headers=API_KEY,
    )
    assert len(client.get("/api/v1/traces?limit=1", headers=API_KEY).json()) == 1
    filtered = client.get("/api/v1/traces?status=failed&agent_name=billing-agent", headers=API_KEY)
    assert len(filtered.json()) == 1
    assert filtered.json()[0]["trace_id"] == "trace-2"
    assert client.get("/api/v1/traces?limit=0", headers=API_KEY).status_code == 422
    assert client.get("/api/v1/traces?status=unknown", headers=API_KEY).status_code == 422


def test_invalid_trace_payload_returns_422(client):
    assert client.post("/api/v1/traces", json=sample(cost_usd=-1), headers=API_KEY).status_code == 422
    assert client.post("/api/v1/traces", json=sample(status="unknown"), headers=API_KEY).status_code == 422


def test_evaluation_is_idempotent(client):
    created = client.post("/api/v1/traces", json=sample(), headers=API_KEY).json()
    url = f"/api/v1/traces/{created['trace_id']}/evaluate"
    first = client.post(url, headers=API_KEY)
    second = client.post(url, headers=API_KEY)
    assert first.status_code == second.status_code == 200
    assert len(first.json()) == len(second.json()) == 3
    assert all(item["trace_id"] == "trace-1" for item in second.json())
    assert {item["evaluator"] for item in second.json()} == {
        "execution_success", "output_nonempty", "cost_budget"
    }


def test_metrics_empty_database_and_aggregates(client):
    empty = client.get("/api/v1/metrics", headers=API_KEY)
    assert empty.status_code == 200
    assert empty.json()["total_traces"] == 0
    assert empty.json()["total_tokens"] == 0

    client.post("/api/v1/traces", json=sample(), headers=API_KEY)
    client.post(
        "/api/v1/traces",
        json=sample(trace_id="trace-2", status="failed", error="boom"),
        headers=API_KEY,
    )
    metrics = client.get("/api/v1/metrics", headers=API_KEY).json()
    assert metrics["total_traces"] == 2
    assert metrics["failed_traces"] == 1
    assert metrics["success_rate"] == 0.5
    assert metrics["total_tokens"] == 60


def test_malformed_content_length_returns_400(client):
    response = client.post(
        "/api/v1/traces", content=b"", headers={**API_KEY, "Content-Length": "not-a-number"}
    )
    assert response.status_code == 400


def test_declared_oversized_body_returns_413(client):
    response = client.post(
        "/api/v1/traces", content=b"x" * 32,
        headers={**API_KEY, "Content-Length": "1000001"},
    )
    assert response.status_code == 413


def test_evaluation_dataset_baseline_accuracy():
    import json
    from pathlib import Path
    from types import SimpleNamespace

    from app.services.evaluators import evaluate_trace

    data = json.loads((Path(__file__).parent / "fixtures" / "evaluation_dataset.json").read_text())
    total = correct = 0
    for case in data:
        trace = SimpleNamespace(
            status=case["status"],
            error=case.get("error"),
            output_data=case["output"],
            cost_usd=case["cost_usd"],
        )
        actual = {item.evaluator: item.passed for item in evaluate_trace(trace)}
        for name, expected in case["expected"].items():
            total += 1
            correct += actual[name] == expected
    assert total == 18 and correct == 18


def test_rate_limit_returns_429_and_retry_after(client):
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
        assert client.get("/api/v1/metrics", headers=API_KEY).status_code == 200
        limited = client.get("/api/v1/metrics", headers=API_KEY)
        assert limited.status_code == 429
        assert int(limited.headers["Retry-After"]) > 0
    finally:
        guard.rate_limit = previous_limit
        guard.clients.clear()


def test_migration_upgrades_legacy_schema_and_deduplicates_evaluations(tmp_path, monkeypatch):
    import sqlite3
    from pathlib import Path

    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, inspect, text

    from app.core.config import settings

    database = tmp_path / "legacy-agentops.db"
    connection = sqlite3.connect(database)
    connection.executescript("""
        CREATE TABLE traces (
            id VARCHAR(64) PRIMARY KEY, trace_id VARCHAR(64) NOT NULL,
            agent_name VARCHAR(120) NOT NULL, status VARCHAR(24) NOT NULL,
            input_data JSON NOT NULL, output_data JSON NOT NULL, metadata JSON NOT NULL,
            duration_ms FLOAT NOT NULL, tokens_in INTEGER NOT NULL, tokens_out INTEGER NOT NULL,
            cost_usd FLOAT NOT NULL, error TEXT, created_at DATETIME NOT NULL
        );
        CREATE TABLE evaluations (
            id INTEGER PRIMARY KEY AUTOINCREMENT, trace_id VARCHAR(64) NOT NULL,
            evaluator VARCHAR(80) NOT NULL, score FLOAT NOT NULL, passed BOOLEAN NOT NULL,
            explanation TEXT NOT NULL, created_at DATETIME NOT NULL,
            FOREIGN KEY(trace_id) REFERENCES traces(id)
        );
        INSERT INTO traces VALUES (
            'storage-1', 'external-1', 'agent', 'completed', '{}', '{}', '{}',
            1, 2, 3, 0.01, NULL, '2026-01-01 00:00:00'
        );
        INSERT INTO evaluations (trace_id, evaluator, score, passed, explanation, created_at)
        VALUES ('storage-1', 'execution_success', 1, 1, 'old result', '2026-01-01 00:00:00');
        INSERT INTO evaluations (trace_id, evaluator, score, passed, explanation, created_at)
        VALUES ('storage-1', 'execution_success', 0, 0, 'latest result', '2026-01-02 00:00:00');
    """)
    connection.commit()
    connection.close()

    monkeypatch.setattr(settings, "database_url", f"sqlite:///{database.as_posix()}")
    backend_dir = Path(__file__).resolve().parents[1]
    config = Config(str(backend_dir / "alembic.ini"))
    config.set_main_option("script_location", str(backend_dir / "migrations"))
    command.upgrade(config, "head")

    engine = create_engine(f"sqlite:///{database.as_posix()}")
    try:
        indexes = {
            item["name"]
            for table in ("traces", "evaluations")
            for item in inspect(engine).get_indexes(table)
        }
        assert "uq_traces_tenant_trace_id" in indexes
        assert "uq_evaluations_trace_evaluator" in indexes
        with engine.connect() as db:
            count = db.scalar(text("SELECT COUNT(*) FROM evaluations"))
            explanation = db.scalar(text("SELECT explanation FROM evaluations"))
        assert count == 1
        assert explanation == "latest result"
    finally:
        engine.dispose()


def test_streamed_body_without_content_length_is_still_limited():
    import asyncio

    from app.middleware import RequestGuardMiddleware

    called = False
    sent = []
    messages = iter([
        {"type": "http.request", "body": b"12345", "more_body": True},
        {"type": "http.request", "body": b"67890", "more_body": False},
    ])

    async def downstream(scope, receive, send):
        nonlocal called
        called = True

    async def receive():
        return next(messages)

    async def send(message):
        sent.append(message)

    middleware = RequestGuardMiddleware(downstream, max_request_bytes=8, rate_limit_per_minute=10)
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/v1/traces",
        "headers": [],
        "client": ("test-client", 1234),
    }
    asyncio.run(middleware(scope, receive, send))
    assert called is False
    assert sent[0]["status"] == 413


def test_chunked_body_is_replayed_as_single_message():
    import asyncio

    from app.middleware import RequestGuardMiddleware

    received = {}

    async def downstream(scope, receive, send):
        message = await receive()
        received["body"] = message["body"]
        received["more_body"] = message["more_body"]

    chunks = iter([
        {"type": "http.request", "body": b"hello", "more_body": True},
        {"type": "http.request", "body": b" ", "more_body": True},
        {"type": "http.request", "body": b"world", "more_body": False},
    ])
    sent = []

    async def receive():
        return next(chunks)

    async def send(message):
        sent.append(message)

    middleware = RequestGuardMiddleware(
        downstream,
        max_request_bytes=100,
        rate_limit_per_minute=10,
    )
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/v1/traces",
        "headers": [],
        "client": ("test-client", 1234),
    }

    asyncio.run(middleware(scope, receive, send))

    assert received == {"body": b"hello world", "more_body": False}


def test_excessive_empty_body_chunks_are_rejected():
    import asyncio

    from app.middleware import RequestGuardMiddleware

    called = False
    sent = []
    chunks = iter([
        {"type": "http.request", "body": b"", "more_body": True}
        for _ in range(11)
    ])

    async def downstream(scope, receive, send):
        nonlocal called
        called = True

    async def receive():
        return next(chunks)

    async def send(message):
        sent.append(message)

    middleware = RequestGuardMiddleware(
        downstream,
        max_request_bytes=100,
        rate_limit_per_minute=10,
        max_body_chunks=10,
    )
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/v1/traces",
        "headers": [],
        "client": ("test-client", 1234),
    }

    asyncio.run(middleware(scope, receive, send))

    assert called is False
    assert sent[0]["status"] == 413
