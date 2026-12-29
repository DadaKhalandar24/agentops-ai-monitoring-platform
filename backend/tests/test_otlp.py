import pytest

from app.services.otlp import OtlpPayloadError, parse_otlp_export

def attribute(key, value, kind="stringValue"):
    return {"key": key, "value": {kind: value}}

def export(spans):
    return {"resourceSpans": [{
        "resource": {"attributes": [attribute("service.name", "checkout-agent")]},
        "scopeSpans": [{"spans": spans}],
    }]}

def span(**overrides):
    value = {
        "traceId": "0123456789abcdef0123456789abcdef",
        "spanId": "0123456789abcdef",
        "name": "invoke_agent",
        "startTimeUnixNano": "1000000000",
        "endTimeUnixNano": "1250000000",
        "attributes": [
            attribute("gen_ai.agent.name", "support-agent"),
            attribute("gen_ai.usage.input_tokens", "12", "intValue"),
            attribute("gen_ai.usage.output_tokens", "8", "intValue"),
            attribute("agentops.cost.usd", 0.002, "doubleValue"),
            attribute("gen_ai.output.messages", '[{"role":"assistant","content":"done"}]'),
        ],
        "status": {"code": 1},
    }
    value.update(overrides)
    return value

def test_parse_otlp_span_maps_agent_metrics_and_duration():
    record = parse_otlp_export(export([span()]))[0]
    assert record["agent_name"] == "support-agent"
    assert record["duration_ms"] == 250.0
    assert record["tokens_in"] == 12
    assert record["tokens_out"] == 8
    assert record["cost_usd"] == 0.002
    assert record["status"] == "completed"
    assert record["trace_id"].endswith(":0123456789abcdef")

def test_parse_otlp_span_preserves_parent_and_resource_metadata():
    record = parse_otlp_export(export([span(parentSpanId="fedcba9876543210")]))[0]
    assert record["input_data"]["parent_span_id"] == "fedcba9876543210"
    assert record["metadata"]["resource_attributes"]["service.name"] == "checkout-agent"
    assert record["metadata"]["telemetry_format"] == "otlp-json"

def test_parse_otlp_error_status_and_exception_event():
    value = span(
        status={"code": 2, "message": "tool failed"},
        events=[{"name": "exception", "attributes": [attribute("exception.message", "timeout")]}],
    )
    record = parse_otlp_export(export([value]))[0]
    assert record["status"] == "failed"
    assert record["error"] == "timeout"

def test_parse_multiple_spans_uses_unique_span_keys():
    records = parse_otlp_export(export([span(), span(spanId="fedcba9876543210")]))
    assert len(records) == 2
    assert records[0]["trace_id"] != records[1]["trace_id"]

def test_rejects_invalid_trace_identifier():
    try:
        parse_otlp_export(export([span(traceId="bad")]))
    except OtlpPayloadError as exc:
        assert "traceId" in str(exc)
    else:
        raise AssertionError("Expected invalid trace ID to be rejected")

def test_rejects_empty_export():
    try:
        parse_otlp_export({"resourceSpans": []})
    except OtlpPayloadError as exc:
        assert "no spans" in str(exc)
    else:
        raise AssertionError("Expected empty export to be rejected")

def test_rejects_invalid_attribute_shape():
    try:
        parse_otlp_export(export([span(attributes="not-an-array")]))
    except OtlpPayloadError as exc:
        assert "attributes" in str(exc)
    else:
        raise AssertionError("Expected malformed attributes to be rejected")

@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("resource", "invalid-object"),
        ("status", "invalid-object"),
        ("events", "invalid-array"),
    ],
)
def test_rejects_invalid_nested_otlp_structures(field, value):
    payload = export([span()])

    if field == "resource":
        payload["resourceSpans"][0]["resource"] = value

    elif field == "status":
        payload["resourceSpans"][0]["scopeSpans"][0]["spans"][0][
            "status"
        ] = value

    elif field == "events":
        payload["resourceSpans"][0]["scopeSpans"][0]["spans"][0][
            "events"
        ] = value

    with pytest.raises(OtlpPayloadError):
        parse_otlp_export(payload)


def test_rejects_non_object_span_events():
    payload = export([span(events=["invalid-event"])])

    with pytest.raises(
        OtlpPayloadError,
        match="Each span event must be an object",
    ):
        parse_otlp_export(payload)


def test_allows_missing_optional_resource_and_status():
    value = span()
    value.pop("status")

    payload = {
        "resourceSpans": [{
            "resource": None,
            "scopeSpans": [{
                "spans": [value]
            }],
        }]
    }

    records = parse_otlp_export(payload)

    assert len(records) == 1
    assert records[0]["status"] == "completed"
    assert records[0]["agent_name"] == "support-agent"


def test_decodes_standard_otlp_base64_identifiers():
    value = span(
        traceId="ASNFZ4mrze8BI0VniavN7w==",
        spanId="ASNFZ4mrze8=",
        parentSpanId="/ty6m3iVghA=",
    )
    record = parse_otlp_export(export([value]))[0]
    assert record["input_data"]["trace_id"] == "0123456789abcdef0123456789abcdef"
    assert record["input_data"]["span_id"] == "0123456789abcdef"
    assert record["input_data"]["parent_span_id"] == "fedcba9876543210"


@pytest.mark.parametrize("trace_id", ["not-base64!!", "AQID", ""])
def test_rejects_invalid_or_wrong_length_base64_trace_ids(trace_id):
    with pytest.raises(OtlpPayloadError, match="traceId"):
        parse_otlp_export(export([span(traceId=trace_id)]))


def test_rejects_invalid_parent_span_identifier():
    with pytest.raises(OtlpPayloadError, match="parentSpanId"):
        parse_otlp_export(export([span(parentSpanId="bad!")]))
