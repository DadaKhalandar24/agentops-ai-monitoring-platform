API_KEY={"X-API-Key":"test-secret"}
def sample(**overrides):
 data={"trace_id":"trace-1","agent_name":"support-agent","status":"completed","input_data":{"question":"hello"},"output_data":{"answer":"hello world"},"duration_ms":120,"tokens_in":10,"tokens_out":20,"cost_usd":0.001};data.update(overrides);return data

def test_health_is_public(client): assert client.get("/api/v1/health").json()["status"]=="ok"
def test_trace_requires_api_key(client): assert client.post("/api/v1/traces",json=sample()).status_code==401
def test_create_and_read_trace(client):
 r=client.post("/api/v1/traces",json=sample(),headers=API_KEY);assert r.status_code==201;tid=r.json()["id"];assert client.get(f"/api/v1/traces/{tid}",headers=API_KEY).json()["agent_name"]=="support-agent"
def test_duplicate_trace_rejected(client):
 body=sample(id="stable-id");assert client.post("/api/v1/traces",json=body,headers=API_KEY).status_code==201;assert client.post("/api/v1/traces",json=body,headers=API_KEY).status_code==409
def test_invalid_metrics_rejected(client): assert client.post("/api/v1/traces",json=sample(cost_usd=-1),headers=API_KEY).status_code==422
def test_evaluation_persists_rule_results(client):
 created=client.post("/api/v1/traces",json=sample(),headers=API_KEY).json();r=client.post(f"/api/v1/traces/{created['id']}/evaluate",headers=API_KEY);assert r.status_code==200;assert {x["evaluator"] for x in r.json()}=={"execution_success","output_nonempty","cost_budget"};assert all(x["passed"] for x in r.json())
def test_metrics_aggregate_traces(client):
 client.post("/api/v1/traces",json=sample(),headers=API_KEY);client.post("/api/v1/traces",json=sample(trace_id="trace-2",status="failed",error="boom"),headers=API_KEY);m=client.get("/api/v1/metrics",headers=API_KEY).json();assert m["total_traces"]==2 and m["failed_traces"]==1 and m["success_rate"]==0.5
def test_evaluation_dataset_baseline_accuracy():
 import json
 from pathlib import Path
 from types import SimpleNamespace
 from app.services.evaluators import evaluate_trace
 data=json.loads((Path(__file__).parent/"fixtures"/"evaluation_dataset.json").read_text());total=correct=0
 for case in data:
  trace=SimpleNamespace(status=case["status"],error=case.get("error"),output_data=case["output"],cost_usd=case["cost_usd"]);actual={x.evaluator:x.passed for x in evaluate_trace(trace)}
  for name,expected in case["expected"].items(): total+=1;correct+=actual[name]==expected
 assert total==18 and correct==18
def test_api_rate_limit_returns_429(client,monkeypatch):
 import app.main as main
 main._rate_limit_events.clear();monkeypatch.setattr(main.settings,"rate_limit_per_minute",1);assert client.get("/api/v1/metrics",headers=API_KEY).status_code==200;r=client.get("/api/v1/metrics",headers=API_KEY);assert r.status_code==429 and r.headers["Retry-After"]=="60"
