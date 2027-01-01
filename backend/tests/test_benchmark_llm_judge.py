import json

import pytest

from scripts.benchmark_llm_judge import load_dataset


VALID_CASE = {
    "id": "test-001",
    "input": {"question": "What is 2+2?"},
    "output": {"answer": "4"},
    "reference": "4",
    "expected_pass": True,
}


def write_dataset(tmp_path, data):
    path = tmp_path / "benchmark.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_loads_valid_dataset(tmp_path):
    path = write_dataset(tmp_path, [VALID_CASE])

    raw, cases = load_dataset(path)

    assert raw
    assert cases == [VALID_CASE]


def test_rejects_empty_dataset(tmp_path):
    path = write_dataset(tmp_path, [])

    with pytest.raises(ValueError, match="non-empty"):
        load_dataset(path)


def test_rejects_non_array_dataset(tmp_path):
    path = write_dataset(tmp_path, {"case": VALID_CASE})

    with pytest.raises(ValueError, match="non-empty"):
        load_dataset(path)


def test_rejects_non_object_case(tmp_path):
    path = write_dataset(tmp_path, ["not-an-object"])

    with pytest.raises(ValueError, match="JSON object"):
        load_dataset(path)


def test_rejects_missing_fields(tmp_path):
    path = write_dataset(tmp_path, [{"id": "missing-fields"}])

    with pytest.raises(ValueError, match="missing fields"):
        load_dataset(path)


def test_rejects_duplicate_ids(tmp_path):
    path = write_dataset(tmp_path, [VALID_CASE, VALID_CASE])

    with pytest.raises(ValueError, match="Duplicate"):
        load_dataset(path)


def test_rejects_empty_case_id(tmp_path):
    case = {**VALID_CASE, "id": " "}
    path = write_dataset(tmp_path, [case])

    with pytest.raises(ValueError, match="ID"):
        load_dataset(path)


@pytest.mark.parametrize("field", ["input", "output"])
def test_rejects_non_object_payloads(tmp_path, field):
    case = {**VALID_CASE, field: "invalid"}
    path = write_dataset(tmp_path, [case])

    with pytest.raises(ValueError, match=field):
        load_dataset(path)


@pytest.mark.parametrize("value", ["false", 0, 1, None])
def test_rejects_non_boolean_expected_pass(tmp_path, value):
    case = {**VALID_CASE, "expected_pass": value}
    path = write_dataset(tmp_path, [case])

    with pytest.raises(ValueError, match="boolean"):
        load_dataset(path)


def test_rejects_invalid_reference_type(tmp_path):
    case = {**VALID_CASE, "reference": []}
    path = write_dataset(tmp_path, [case])

    with pytest.raises(ValueError, match="reference"):
        load_dataset(path)


def test_rejects_invalid_json(tmp_path):
    path = tmp_path / "benchmark.json"
    path.write_text("{invalid json", encoding="utf-8")

    with pytest.raises(ValueError, match="Invalid benchmark JSON"):
        load_dataset(path)


def test_rejects_invalid_utf8(tmp_path):
    path = tmp_path / "benchmark.json"
    path.write_bytes(b"\xff")

    with pytest.raises(ValueError, match="Invalid benchmark JSON"):
        load_dataset(path)
