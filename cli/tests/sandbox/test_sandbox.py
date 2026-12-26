"""Sandbox integration tests (SPEC §10.4). Real AWS, read-only, run by a person.

Not part of the default run. Needs:
    INFRAVIZ_SANDBOX=1
    INFRAVIZ_SANDBOX_PROFILE=<profile that assumes the sandbox scan role>
    INFRAVIZ_SANDBOX_OUTPUTS=<path to `terraform output -json` of tests/sandbox/terraform>
Compares a real scan against what Terraform created. IDs come from the outputs, so nothing
that changes between runs is hard-coded.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest

from infraviz.analyze import analyze
from infraviz.scan import ScanOptions, run_scan
from infraviz.schema.integrity import check_integrity
from infraviz.schema.models import Snapshot
from infraviz.session import GuardedSession

pytestmark = [
    pytest.mark.aws_sandbox,
    pytest.mark.skipif(
        os.environ.get("INFRAVIZ_SANDBOX") != "1",
        reason="set INFRAVIZ_SANDBOX=1 to run against the sandbox account",
    ),
]


@pytest.fixture(scope="module")
def expected() -> dict[str, Any]:
    path = Path(os.environ["INFRAVIZ_SANDBOX_OUTPUTS"])
    outputs = json.loads(path.read_text())
    return {"region": outputs["region"]["value"], **outputs["expected"]["value"]}


@pytest.fixture(scope="module")
def snap(expected: dict[str, Any]) -> Snapshot:
    # The default test fixtures inject fake credentials; a real scan must not see them.
    saved = {
        k: os.environ.pop(k, None)
        for k in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN")
    }
    try:
        session = GuardedSession(
            profile_name=os.environ["INFRAVIZ_SANDBOX_PROFILE"], region_name=expected["region"]
        )
        scanned = run_scan(session, ScanOptions(regions=[expected["region"]]))
    finally:
        for k, v in saved.items():
            if v is not None:
                os.environ[k] = v
    out_dir = os.environ.get("INFRAVIZ_SANDBOX_SNAPSHOT_DIR")
    result, _ = analyze(scanned)
    if out_dir:  # keep the real snapshot for a person to inspect; never commit it
        Path(out_dir, "sandbox-snapshot.json").write_text(result.model_dump_json(indent=2))
    return result


def node(snap: Snapshot, short_id: str) -> Any:
    return next(n for n in snap.nodes if n.id.rsplit("/", 1)[-1].rsplit(":", 1)[-1] == short_id)


def rels(snap: Snapshot, kind: str, source: str) -> list[Any]:
    return [r for r in snap.relationships if r.kind.value == kind and r.source == source]


def test_collection_has_no_permission_or_client_errors(snap: Snapshot) -> None:
    """V-002: every allowlisted action name in the generated policy is right."""
    bad = [
        (o.service, o.operation, o.error_code)
        for o in snap.collection.operations
        if o.error_class and o.error_class.value in ("permission", "client")
    ]
    assert bad == []
    assert check_integrity(snap).errors == []


def test_t01_secondary_eni(snap: Snapshot, expected: dict[str, Any]) -> None:
    inst = node(snap, expected["instance_id"])
    assert inst.containment.parent.endswith(expected["private_subnet_ids"][0])
    eni = node(snap, expected["secondary_eni_id"])
    assert [r.target for r in rels(snap, "eni_attached_to", eni.id)] == [inst.id]
    assert rels(snap, "eni_in_subnet", eni.id)[0].target.endswith(expected["mixed_subnet_id"])
    assert rels(snap, "uses_security_group", eni.id)[0].target.endswith(expected["secondary_sg_id"])


def test_t02_t03_t05_routing(snap: Snapshot, expected: dict[str, Any]) -> None:
    mixed = node(snap, expected["mixed_subnet_id"]).properties.routing_summary.classification
    assert mixed.ipv6.value == "public_route"
    if expected["nat_enabled"]:
        assert mixed.ipv4.value == "nat_egress"
    for sid in expected["private_subnet_ids"]:
        subnet = node(snap, sid)
        assert subnet.properties.routing_summary.classification.ipv6.value == "egress_only"
        (rt,) = rels(snap, "subnet_route_table", subnet.id)
        assert rt.certainty.value == "derived" and rt.evidence[0].rule_id == "DERIVE-MAIN-RT"


def test_t08_alb_three_azs(snap: Snapshot, expected: dict[str, Any]) -> None:
    if not expected["alb_arn"]:
        pytest.skip("ALB disabled")
    assert len(rels(snap, "lb_in_subnet", expected["alb_arn"])) == 3


def test_t09_ip_targets(snap: Snapshot, expected: dict[str, Any]) -> None:
    if not expected["ip_target_group_arn"]:
        pytest.skip("ALB disabled")
    targets = {r.target: r for r in rels(snap, "targets", expected["ip_target_group_arn"])}
    eni = node(snap, expected["secondary_eni_id"]).id
    assert targets[eni].certainty.value == "derived"
    assert any(t.startswith("external:") and t.endswith("ip:10.99.0.10") for t in targets)


def test_t13_rds_subnet_derived(snap: Snapshot, expected: dict[str, Any]) -> None:
    if not expected["rds_arn"]:
        pytest.skip("RDS disabled")
    rds = next(n for n in snap.nodes if n.id == expected["rds_arn"])
    assert rds.containment.certainty.value == "derived"
    assert rds.containment.evidence[0].rule_id == "DERIVE-RDS-SINGLE-SUBNET-AZ"


def test_t24_bucket_region_and_bpa(snap: Snapshot, expected: dict[str, Any]) -> None:
    """V-005 (BucketRegion in paginated ListBuckets) and V-008 (not-configured codes)."""
    bucket = next(n for n in snap.nodes if n.name == expected["bpa_off_bucket"])
    assert bucket.properties.region == expected["region"]
    flags = bucket.properties.bpa_bucket
    assert flags is not None and flags != "not_collected"
    assert not any(flags.model_dump().values())
