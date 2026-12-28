from types import SimpleNamespace

import pytest

from app.services.evaluators import evaluate_trace


@pytest.mark.parametrize(
    ("output", "expected"),
    [
        ({}, False),
        ({"answer": ""}, False),
        ({"answer": "   "}, False),
        ({"answer": None}, False),
        ({"answer": {"text": "  "}}, False),
        ({"answer": ["", None, {}]}, False),
        ({"answer": "A useful response"}, True),
        ({"result": {"items": ["valid result"]}}, True),
        ({"answer": 0}, True),
        ({"answer": False}, True),
    ],
)
def test_output_nonempty_detection(output, expected):
    trace = SimpleNamespace(
        status="completed",
        error=None,
        output_data=output,
        cost_usd=0.001,
    )

    results = {
        result.evaluator: result
        for result in evaluate_trace(trace)
    }

    assert results["output_nonempty"].passed is expected
    assert results["output_nonempty"].score == (
        1.0 if expected else 0.0
    )


def test_other_evaluators_remain_unchanged():
    trace = SimpleNamespace(
        status="completed",
        error=None,
        output_data={"answer": ""},
        cost_usd=0.001,
    )

    results = {
        result.evaluator: result
        for result in evaluate_trace(trace)
    }

    assert results["execution_success"].passed is True
    assert results["cost_budget"].passed is True
    assert results["output_nonempty"].passed is False
