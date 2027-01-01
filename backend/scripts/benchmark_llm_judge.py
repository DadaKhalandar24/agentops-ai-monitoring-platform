"""Run a labelled, reproducible LLM-judge benchmark.

Usage from backend/: python scripts/benchmark_llm_judge.py --dataset tests/fixtures/judge_benchmark.json
The output includes the configured model and dataset SHA-256 for comparisons.
"""

import argparse
import asyncio
import hashlib
import json
from pathlib import Path
from typing import Any

from app.services.llm_judge import judge_output


REQUIRED_FIELDS = {
    "id",
    "input",
    "output",
    "reference",
    "expected_pass",
}


def validate_dataset(cases: object) -> list[dict[str, Any]]:
    """Validate benchmark cases before making any provider calls."""
    if not isinstance(cases, list) or not cases:
        raise ValueError("Benchmark dataset must be a non-empty JSON array")

    seen_ids: set[str] = set()

    for index, case in enumerate(cases, start=1):
        if not isinstance(case, dict):
            raise ValueError(f"Case {index} must be a JSON object")

        missing = REQUIRED_FIELDS - case.keys()
        if missing:
            fields = ", ".join(sorted(missing))
            raise ValueError(f"Case {index} missing fields: {fields}")

        case_id = case["id"]
        if not isinstance(case_id, str) or not case_id.strip():
            raise ValueError(f"Case {index} must have a non-empty string ID")
        if case_id in seen_ids:
            raise ValueError(f"Duplicate benchmark case ID: {case_id}")
        seen_ids.add(case_id)

        for field in ("input", "output"):
            if not isinstance(case[field], dict):
                raise ValueError(f"Case {case_id}: {field} must be a JSON object")

        if case["reference"] is not None and not isinstance(case["reference"], str):
            raise ValueError(f"Case {case_id}: reference must be a string or null")

        if not isinstance(case["expected_pass"], bool):
            raise ValueError(f"Case {case_id}: expected_pass must be a boolean")

    return cases


def load_dataset(path: Path) -> tuple[bytes, list[dict[str, Any]]]:
    """Read, decode and validate a benchmark dataset."""
    raw = path.read_bytes()
    try:
        parsed = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"Invalid benchmark JSON: {exc}") from exc

    return raw, validate_dataset(parsed)


async def run(path: Path) -> None:
    raw, cases = load_dataset(path)
    correct = 0
    scores = []
    model_name = None

    for case in cases:
        result = await judge_output(case["input"], case["output"], case["reference"])
        model_name = result.model
        expected = case["expected_pass"]
        correct += result.passed == expected
        scores.append(result.score)
        print(
            json.dumps(
                {
                    "id": case["id"],
                    "expected": expected,
                    "actual": result.passed,
                    "score": result.score,
                    "rationale": result.rationale,
                }
            )
        )

    total = len(cases)
    print(
        json.dumps(
            {
                "model": model_name or "unknown",
                "dataset_sha256": hashlib.sha256(raw).hexdigest(),
                "cases": total,
                "accuracy": correct / total,
                "mean_score": sum(scores) / total,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=Path, required=True)
    asyncio.run(run(parser.parse_args().dataset))
