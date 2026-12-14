"""Integrity checks for curated JSON and JSONL legal datasets under Datasets/."""

import json

from config import BASE_DIR

DATASETS_DIR = BASE_DIR / "Datasets"


def test_curated_seed_jsonl_is_valid_and_has_unique_record_ids():
    seed_file = DATASETS_DIR / "egypt_citizen_law_seed.jsonl"
    assert seed_file.exists(), "Expected Datasets/egypt_citizen_law_seed.jsonl to exist"

    record_ids: set[str] = set()
    lines = [line for line in seed_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(lines) > 0

    for line_no, raw_line in enumerate(lines, start=1):
        record = json.loads(raw_line)
        assert isinstance(record, dict), f"Line {line_no} is not a JSON object"
        record_id = record.get("record_id")
        assert record_id, f"Line {line_no} missing 'record_id'"
        assert record_id not in record_ids, f"Duplicate record_id '{record_id}' on line {line_no}"
        record_ids.add(record_id)
        assert record.get("record_type"), f"Line {line_no} missing 'record_type'"
        assert record.get("language") == "ar", f"Line {line_no} expected Arabic language tag"


def test_catalog_json_files_parse_cleanly():
    for filename in ("citizen_law_priority_catalog.json", "legal_sources_catalog.json"):
        catalog_path = DATASETS_DIR / filename
        assert catalog_path.exists(), f"Missing {filename}"
        parsed = json.loads(catalog_path.read_text(encoding="utf-8"))
        assert isinstance(parsed, (dict, list))
        assert len(parsed) > 0
