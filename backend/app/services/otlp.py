"""Translate OTLP/HTTP JSON trace exports into AgentOps span records."""
from __future__ import annotations

import base64
import binascii
from typing import Any


class OtlpPayloadError(ValueError):
    """Raised when an OTLP export has an invalid or unsupported shape."""


def _decode_identifier(value: Any, byte_length: int, field: str) -> str:
    """Decode an OTLP protobuf JSON bytes field to canonical lowercase hex.

    Accept legacy hexadecimal IDs for backward compatibility with early
    AgentOps preview clients; standard OTLP/HTTP JSON uses Base64.
    """
    if not isinstance(value, str) or not value:
        raise OtlpPayloadError(f"OTLP {field} must be a non-empty Base64 string")
    if len(value) == byte_length * 2:
        try:
            raw = bytes.fromhex(value)
            if len(raw) == byte_length:
                return raw.hex()
        except ValueError:
            pass
    try:
        raw = base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise OtlpPayloadError(f"OTLP {field} must be valid Base64") from exc
    if len(raw) != byte_length:
        raise OtlpPayloadError(f"OTLP {field} must decode to exactly {byte_length} bytes")
    return raw.hex()


def _require_object(
    value: Any,
    field: str,
    *,
    allow_none: bool = False,
) -> dict[str, Any]:
    if value is None and allow_none:
        return {}

    if not isinstance(value, dict):
        raise OtlpPayloadError(f"{field} must be an object")

    return value


def _attribute_value(value: dict[str, Any]) -> Any:
    for key in ("stringValue", "intValue", "doubleValue", "boolValue",
                "bytesValue", "arrayValue", "kvlistValue"):
        if key in value:
            return value[key]
    return None


def _attributes(items: Any) -> dict[str, Any]:
    if items is None:
        return {}
    if not isinstance(items, list):
        raise OtlpPayloadError("OTLP attributes must be an array")
    result: dict[str, Any] = {}
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("key"), str):
            raise OtlpPayloadError("Each OTLP attribute must contain a string key")
        raw = item.get("value")
        if isinstance(raw, dict):
            result[item["key"]] = _attribute_value(raw)
    return result


def _number(value: Any, default: int = 0) -> int:
    try:
        return max(0, int(value))
    except (TypeError, ValueError, OverflowError):
        return default


def _nano_duration_ms(start: Any, end: Any) -> float:
    start_ns, end_ns = _number(start), _number(end)
    if not start_ns or end_ns < start_ns:
        return 0.0
    return round((end_ns - start_ns) / 1_000_000, 3)


def parse_otlp_export(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Convert OTLP ExportTraceServiceRequest JSON to AgentOps span payloads."""
    if not isinstance(payload, dict):
        raise OtlpPayloadError("OTLP export body must be a JSON object")
    resource_spans = payload.get("resourceSpans")
    if not isinstance(resource_spans, list):
        raise OtlpPayloadError("OTLP export requires a resourceSpans array")

    records: list[dict[str, Any]] = []
    for resource_group in resource_spans:
        if not isinstance(resource_group, dict):
            raise OtlpPayloadError("Each resourceSpans item must be an object")
        resource = _require_object(
            resource_group.get("resource"),
            "resource",
            allow_none=True,
        )
        resource_attrs = _attributes(resource.get("attributes"))
        service_name = resource_attrs.get("service.name") or "unknown-agent"
        scope_groups = resource_group.get("scopeSpans", [])
        if not isinstance(scope_groups, list):
            raise OtlpPayloadError("scopeSpans must be an array")
        for scope_group in scope_groups:
            if not isinstance(scope_group, dict):
                raise OtlpPayloadError("Each scopeSpans item must be an object")
            spans = scope_group.get("spans", [])
            if not isinstance(spans, list):
                raise OtlpPayloadError("spans must be an array")
            for span in spans:
                if not isinstance(span, dict):
                    raise OtlpPayloadError("Each span must be an object")
                trace_id = _decode_identifier(span.get("traceId"), 16, "traceId")
                span_id = _decode_identifier(span.get("spanId"), 8, "spanId")
                parent_span_id = span.get("parentSpanId")
                if parent_span_id:
                    parent_span_id = _decode_identifier(parent_span_id, 8, "parentSpanId")

                attrs = _attributes(span.get("attributes"))
                agent_name = attrs.get("gen_ai.agent.name") or attrs.get("service.name") or service_name
                status = _require_object(
                    span.get("status"),
                    "span status",
                    allow_none=True,
                )
                failed = status.get("code") == 2
                events = span.get("events") or []

                if not isinstance(events, list):
                    raise OtlpPayloadError("span events must be an array")

                error_message = None
                for event in events:
                    if not isinstance(event, dict):
                        raise OtlpPayloadError(
                            "Each span event must be an object"
                        )
                    event_attrs = _attributes(event.get("attributes", []))
                    if event.get("name") == "exception":
                        error_message = event_attrs.get("exception.message")
                        break

                tokens_in = _number(attrs.get(
                    "gen_ai.usage.input_tokens", attrs.get("gen_ai.usage.prompt_tokens")
                ))
                tokens_out = _number(attrs.get(
                    "gen_ai.usage.output_tokens", attrs.get("gen_ai.usage.completion_tokens")
                ))
                cost = attrs.get("agentops.cost.usd", attrs.get("gen_ai.cost.usd", 0))
                try:
                    cost_usd = max(0.0, float(cost))
                except (TypeError, ValueError, OverflowError):
                    cost_usd = 0.0

                records.append({
                    "id": f"{trace_id}:{span_id}",
                    "trace_id": f"{trace_id}:{span_id}",
                    "agent_name": str(agent_name)[:120],
                    "status": "failed" if failed else "completed",
                    "input_data": {
                        "span_name": str(span.get("name") or "unnamed-span"),
                        "trace_id": trace_id,
                        "span_id": span_id,
                        "parent_span_id": parent_span_id,
                        "kind": span.get("kind"),
                        "input_messages": attrs.get("gen_ai.input.messages"),
                    },
                    "output_data": (
                        {"output_messages": attrs["gen_ai.output.messages"]}
                        if "gen_ai.output.messages" in attrs else {}
                    ),
                    "metadata": {
                        "telemetry_format": "otlp-json",
                        "resource_attributes": resource_attrs,
                        "span_attributes": attrs,
                    },
                    "duration_ms": _nano_duration_ms(
                        span.get("startTimeUnixNano"), span.get("endTimeUnixNano")
                    ),
                    "tokens_in": tokens_in,
                    "tokens_out": tokens_out,
                    "cost_usd": cost_usd,
                    "error": str(error_message)[:10000] if error_message else (
                        str(status.get("message"))[:10000] if failed and status.get("message") else None
                    ),
                })
    if not records:
        raise OtlpPayloadError("OTLP export contains no spans")
    return records
