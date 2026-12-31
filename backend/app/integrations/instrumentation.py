"""Dependency-light wrappers for LangGraph and CrewAI execution boundaries."""
from __future__ import annotations
import contextvars
import functools
import inspect
import logging
import os
import time
import uuid
from typing import Any, Callable
import httpx

logger = logging.getLogger(__name__)
_trace_id: contextvars.ContextVar[str | None] = contextvars.ContextVar("agentops_trace_id", default=None)
_parent_span: contextvars.ContextVar[str | None] = contextvars.ContextVar("agentops_parent_span", default=None)


def _emit(name: str, framework: str, trace_id: str, span_id: str, parent_id: str | None,
          started: float, status: str, output: Any = None, error: str | None = None) -> None:
    endpoint, api_key = os.getenv("AGENTOPS_ENDPOINT"), os.getenv("AGENTOPS_API_KEY")
    if not endpoint or not api_key:
        return
    body = {"trace_id": f"{trace_id}:{span_id}", "agent_name": name, "status": status,
            "input_data": {"trace_id": trace_id, "span_id": span_id, "parent_span_id": parent_id},
            "output_data": {"result": str(output)[:2000]} if output is not None and status == "completed" else {},
            "metadata": {"instrumentation": "agentops-python", "framework": framework},
            "duration_ms": round((time.perf_counter() - started) * 1000, 3), "error": error}
    try:
        httpx.post(endpoint.rstrip("/") + "/api/v1/traces", json=body,
                   headers={"X-API-Key": api_key}, timeout=3.0)
    except Exception:
        logger.exception("AgentOps telemetry delivery failed")


def instrument_callable(name: str | None = None, framework: str = "custom"):
    """Decorate a sync/async call; nested decorated calls share a trace ID."""
    def decorate(fn: Callable):
        span_name = name or fn.__qualname__
        if inspect.iscoroutinefunction(fn):
            @functools.wraps(fn)
            async def async_wrapper(*args, **kwargs):
                trace = _trace_id.get() or uuid.uuid4().hex
                parent = _parent_span.get()
                trace_token = _trace_id.set(trace)
                span = uuid.uuid4().hex[:16]
                parent_token = _parent_span.set(span)
                started = time.perf_counter()
                try:
                    result = await fn(*args, **kwargs)
                    _emit(span_name, framework, trace, span, parent, started, "completed", result)
                    return result
                except Exception as exc:
                    _emit(span_name, framework, trace, span, parent, started, "failed", error=str(exc))
                    raise
                finally:
                    _parent_span.reset(parent_token)
                    _trace_id.reset(trace_token)
            return async_wrapper
        @functools.wraps(fn)
        def sync_wrapper(*args, **kwargs):
            trace = _trace_id.get() or uuid.uuid4().hex
            parent = _parent_span.get()
            trace_token = _trace_id.set(trace)
            span = uuid.uuid4().hex[:16]
            parent_token = _parent_span.set(span)
            started = time.perf_counter()
            try:
                result = fn(*args, **kwargs)
                _emit(span_name, framework, trace, span, parent, started, "completed", result)
                return result
            except Exception as exc:
                _emit(span_name, framework, trace, span, parent, started, "failed", error=str(exc))
                raise
            finally:
                _parent_span.reset(parent_token)
                _trace_id.reset(trace_token)
        return sync_wrapper
    return decorate


def instrument_langgraph(graph: Any, name: str = "langgraph"):
    """Wrap a LangGraph-compatible graph without importing LangGraph."""
    class InstrumentedGraph:
        def invoke(self, *args, **kwargs):
            return instrument_callable(name, "langgraph")(graph.invoke)(*args, **kwargs)
        async def ainvoke(self, *args, **kwargs):
            return await instrument_callable(name, "langgraph")(graph.ainvoke)(*args, **kwargs)
        def __getattr__(self, item):
            return getattr(graph, item)
    return InstrumentedGraph()


def instrument_crewai(crew: Any, name: str = "crewai"):
    """Wrap a CrewAI-compatible Crew without importing CrewAI."""
    class InstrumentedCrew:
        def kickoff(self, *args, **kwargs):
            return instrument_callable(name, "crewai")(crew.kickoff)(*args, **kwargs)
        async def kickoff_async(self, *args, **kwargs):
            return await instrument_callable(name, "crewai")(crew.kickoff_async)(*args, **kwargs)
        def __getattr__(self, item):
            return getattr(crew, item)
    return InstrumentedCrew()
