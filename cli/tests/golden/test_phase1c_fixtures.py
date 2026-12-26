"""Pinned redacted / trimmed snapshots of the sample world. The viewer E2E tests load them."""

from __future__ import annotations

import json

from infraviz.redact import redact
from infraviz.schema.enums import RedactionLevel
from infraviz.schema.integrity import check_integrity
from infraviz.schema.models import Snapshot
from infraviz.trim import trim
from sample_world import build
from worlds import assert_golden

SALT = bytes(range(32))


def test_sample_strict_fixture() -> None:
    doc = json.loads(build().scan().model_dump_json())
    snap = Snapshot.model_validate(redact(doc, RedactionLevel.STRICT, SALT))
    assert check_integrity(snap).errors == []
    assert_golden("sample-strict", snap)


def test_sample_trimmed_fixture() -> None:
    b = build()
    b.vpc("vpc-other", "10.99.0.0/16", name="other-vpc").subnet(
        "subnet-other", "vpc-other", "a", "10.99.1.0/24", name="other-subnet"
    )
    b.instance("i-other", [("eni-other", "subnet-other", "10.99.1.10", [])], name="other-web")
    tg = b.w.keyed[("elbv2", b.r, "DescribeTargetHealth")]
    next(iter(tg.values())).append(
        {"Target": {"Id": "i-other", "Port": 8080}, "TargetHealth": {"State": "healthy"}}
    )
    doc = json.loads(b.scan().model_dump_json())
    snap = Snapshot.model_validate(trim(doc, ["vpc-0a1"]))
    assert check_integrity(snap).errors == []
    assert [n.name for n in snap.nodes if n.out_of_scope] == ["other-web"]
    assert_golden("sample-trimmed", snap)
