"""Compatibility import for optional framework instrumentation."""
from app.integrations.instrumentation import instrument_callable, instrument_crewai, instrument_langgraph

__all__ = ["instrument_callable", "instrument_crewai", "instrument_langgraph"]
