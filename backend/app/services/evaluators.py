from dataclasses import dataclass
from typing import Any

@dataclass(frozen=True)
class EvaluationResult:
    evaluator: str
    score: float
    passed: bool
    explanation: str

def evaluate_trace(trace: Any) -> list[EvaluationResult]:
    """Deterministic, explainable baseline evaluators; no external model required."""
    output = trace.output_data or {}
    text = str(output.get("answer", output.get("text", ""))).strip()
    error_free = trace.status == "completed" and not trace.error
    nonempty = bool(text or output)
    bounded_cost = trace.cost_usd <= 0.10
    return [
        EvaluationResult("execution_success", 1.0 if error_free else 0.0, error_free,
                         "Execution completed without an error." if error_free else "Run failed or contains an error."),
        EvaluationResult("output_nonempty", 1.0 if nonempty else 0.0, nonempty,
                         "Output contains content." if nonempty else "Output is empty."),
        EvaluationResult("cost_budget", 1.0 if bounded_cost else 0.0, bounded_cost,
                         "Cost is within the $0.10 baseline budget." if bounded_cost else "Cost exceeded the $0.10 baseline budget."),
    ]
