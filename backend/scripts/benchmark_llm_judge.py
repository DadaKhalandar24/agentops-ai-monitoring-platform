"""Run a labelled, reproducible LLM-judge benchmark.

Usage from backend/: python scripts/benchmark_llm_judge.py --dataset tests/fixtures/judge_benchmark.json
The output includes the configured model and dataset SHA-256 for comparisons.
"""
import argparse
import asyncio
import hashlib
import json
from pathlib import Path
from app.services.llm_judge import judge_output


async def run(path: Path) -> None:
    raw = path.read_bytes()
    cases = json.loads(raw)
    correct = 0
    scores = []
    model_name = None
    for case in cases:
        result = await judge_output(case["input"], case["output"], case["reference"])
        model_name = result.model
        expected = bool(case["expected_pass"])
        correct += result.passed == expected
        scores.append(result.score)
        print(json.dumps({"id": case["id"], "expected": expected, "actual": result.passed,
                          "score": result.score, "rationale": result.rationale}))
    total = len(cases)
    print(json.dumps({"model": model_name or "unknown",
                      "dataset_sha256": hashlib.sha256(raw).hexdigest(), "cases": total,
                      "accuracy": correct / total if total else 0,
                      "mean_score": sum(scores) / total if total else 0}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=Path, required=True)
    asyncio.run(run(parser.parse_args().dataset))
