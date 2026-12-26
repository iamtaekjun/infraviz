from __future__ import annotations

import copy
from typing import Any

import pytest
from pydantic import ValidationError

from infraviz.migrate import MigrationError, migrate
from infraviz.schema.integrity import check_integrity
from infraviz.schema.models import Snapshot


def _codes(doc: dict[str, Any]) -> set[str]:
    return {e.split(" ", 1)[0] for e in check_integrity(Snapshot.model_validate(doc)).errors}


def test_sample_passes(sample_doc: dict[str, Any]) -> None:
    report = check_integrity(Snapshot.model_validate(sample_doc))
    assert report.errors == []


def test_sample_is_pipeline_output() -> None:
    """examples/sample-snapshot.json must be exactly scan + analyze for sample_world.
    INFRAVIZ_UPDATE_GOLDEN=1 rewrites it."""
    import os
    from pathlib import Path

    from sample_world import build
    from worlds import canonical

    path = Path(__file__).resolve().parents[3] / "examples" / "sample-snapshot.json"
    from infraviz.analyze import analyze

    text = canonical(analyze(build().scan())[0], tool_version="sample")
    if os.environ.get("INFRAVIZ_UPDATE_GOLDEN") == "1":
        path.write_text(text, encoding="utf-8")
    assert path.read_text(encoding="utf-8") == text


def test_round_trip_is_stable(sample_doc: dict[str, Any]) -> None:
    once = Snapshot.model_validate(sample_doc).model_dump(mode="json")
    assert once == sample_doc


def test_migrate_identity(sample_doc: dict[str, Any]) -> None:
    before = copy.deepcopy(sample_doc)
    assert migrate(sample_doc, "2.0") == sample_doc
    assert sample_doc == before


def test_migrate_unknown_path(sample_doc: dict[str, Any]) -> None:
    with pytest.raises(MigrationError):
        migrate({**sample_doc, "schema_version": "1.0"}, "2.0")


def test_unknown_node_type_rejected(sample_doc: dict[str, Any]) -> None:
    sample_doc["nodes"][0]["type"] = "dynamodb_table"
    with pytest.raises(ValidationError):
        Snapshot.model_validate(sample_doc)


def test_unknown_fields_ignored(sample_doc: dict[str, Any]) -> None:
    sample_doc["metadata"]["future_field"] = 1
    Snapshot.model_validate(sample_doc)


# --- T42: integrity failures -------------------------------------------------


def _find(doc: dict[str, Any], node_type: str) -> dict[str, Any]:
    return next(n for n in doc["nodes"] if n["type"] == node_type)


def test_t42_duplicate_node_id(sample_doc: dict[str, Any]) -> None:
    sample_doc["nodes"].append(copy.deepcopy(_find(sample_doc, "vpc")))
    assert "E1" in _codes(sample_doc)


def test_t42_dangling_relationship(sample_doc: dict[str, Any]) -> None:
    sample_doc["relationships"][0]["target"] = "arn:missing"
    assert "E3" in _codes(sample_doc)


def test_t42_relationship_type_combination(sample_doc: dict[str, Any]) -> None:
    rel = next(r for r in sample_doc["relationships"] if r["kind"] == "eni_in_subnet")
    rel["target"] = _find(sample_doc, "vpc")["id"]
    assert "E3" in _codes(sample_doc)


def test_t42_containment_cycle(sample_doc: dict[str, Any]) -> None:
    vpc, region = _find(sample_doc, "vpc"), _find(sample_doc, "region")
    region["containment"]["parent"] = vpc["id"]
    assert "E2" in _codes(sample_doc)


def test_t42_wrong_parent_type(sample_doc: dict[str, Any]) -> None:
    _find(sample_doc, "ec2_instance")["containment"]["parent"] = _find(sample_doc, "vpc")["id"]
    assert "E2" in _codes(sample_doc)


def test_t42_stub_with_children(sample_doc: dict[str, Any]) -> None:
    sample_doc["metadata"]["scope"]["trimmed"] = True
    _find(sample_doc, "vpc")["out_of_scope"] = True
    assert "E7" in _codes(sample_doc)


def test_t42_stub_in_untrimmed_snapshot(sample_doc: dict[str, Any]) -> None:
    _find(sample_doc, "s3_bucket")["out_of_scope"] = True
    assert "E7" in _codes(sample_doc)


def test_t42_missing_premise(sample_doc: dict[str, Any]) -> None:
    rel = next(r for r in sample_doc["relationships"] if r["certainty"] == "derived")
    rel["evidence"][0]["premises"][0]["id"] = "arn:missing"
    assert "E4" in _codes(sample_doc)


def test_t42_redaction_fingerprint_required(sample_doc: dict[str, Any]) -> None:
    sample_doc["metadata"]["redaction"]["level"] = "basic"
    assert "E8" in _codes(sample_doc)


def test_t42_disallowed_finding_combination(sample_doc: dict[str, Any]) -> None:
    sample_doc["findings"].append(
        {
            "id": "finding:0000000000000000",
            "rule_id": "NET-004",
            "rule_version": 1,
            "category": "configuration_exposure",
            "exposure_type": "none",
            "severity": "info",
            "confidence": "high",
            "resource_ids": [_find(sample_doc, "security_group")["id"]],
            "title": "t",
            "decision": {"basis": "single_setting"},
            "evidence": [],
            "missing_data": [],
            "limitations": [],
        }
    )
    assert "E9" in _codes(sample_doc)


def test_t42_derived_without_derivation_evidence(sample_doc: dict[str, Any]) -> None:
    rel = next(r for r in sample_doc["relationships"] if r["certainty"] == "confirmed")
    rel["certainty"] = "derived"
    assert "E4" in _codes(sample_doc)
