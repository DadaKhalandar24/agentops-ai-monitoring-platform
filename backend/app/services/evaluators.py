from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class EvaluationResult:
    evaluator: str
    score: float
    passed: bool
    explanation: str


def _contains_content(value: Any) -> bool:
    """Return whether a JSON-compatible value contains meaningful content."""
    if value is None:
        return False

    if isinstance(value, str):
        return bool(value.strip())

    if isinstance(value, dict):
        return any(_contains_content(item) for item in value.values())

    if isinstance(value, (list, tuple)):
        return any(_contains_content(item) for item in value)

    return True


def evaluate_trace(trace: Any) -> list[EvaluationResult]:
    """Deterministic, explainable baseline evaluators; no external model required."""
    output = trace.output_data or {}
    error_free = trace.status == "completed" and not trace.error
    nonempty = _contains_content(output)
    bounded_cost = trace.cost_usd <= 0.10

    return [
        EvaluationResult(
            "execution_success",
            1.0 if error_free else 0.0,
            error_free,
            "Execution completed without an error."
            if error_free else "Run failed or contains an error.",
        ),
        EvaluationResult(
            "output_nonempty",
            1.0 if nonempty else 0.0,
            nonempty,
            "Output contains meaningful content."
            if nonempty else "Output is empty.",
        ),
        EvaluationResult(
            "cost_budget",
            1.0 if bounded_cost else 0.0,
            bounded_cost,
            "Cost is within the $0.10 baseline budget."
            if bounded_cost else "Cost exceeded the $0.10 baseline budget.",
        ),
    ]
