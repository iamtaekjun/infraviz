"""`infraviz trim` (SPEC §5.4): out_of_scope stubs, integrity after trim (Phase 1c DoD)."""

from __future__ import annotations

import json
from typing import Any

import pytest

from infraviz.schema.integrity import check_integrity
from infraviz.schema.models import Snapshot
from infraviz.trim import TrimError, trim
from worlds import B, ingress, route


def two_vpcs() -> dict[str, Any]:
    b = B().vpc("vpc-a", "10.0.0.0/16").vpc("vpc-b", "10.1.0.0/16")
    b.subnet("subnet-a", "vpc-a", cidr="10.0.1.0/24").subnet(
        "subnet-b", "vpc-b", cidr="10.1.1.0/24"
    )
    b.rt("rtb-a", [route("0.0.0.0/0", GatewayId="igw-a")], ["subnet-a"], vpc="vpc-a", main=True)
    b.rt("rtb-b", [], vpc="vpc-b", main=True)
    b.igw("igw-a", "vpc-a")
    b.sg("sg-a", [ingress("tcp", 443, 443, "0.0.0.0/0")], vpc="vpc-a")
    b.sg("sg-b", vpc="vpc-b")
    b.instance("i-a", [("eni-a", "subnet-a", "10.0.1.10", ["sg-a"])])
    # Instance in vpc-b behind an LB in vpc-a? Not possible in AWS; use an IP target instead:
    b.instance("i-b", [("eni-b", "subnet-b", "10.1.1.10", ["sg-b"])])
    tg = b.tg(
        "tg-a",
        "instance",
        vpc="vpc-a",
        targets=[{"Id": "i-a", "Port": 80}, {"Id": "i-b", "Port": 80}],
    )
    lb = b.lb("lb-a", ["subnet-a"], ["sg-a"], vpc="vpc-a")
    b.listener(lb, 80, "HTTP", tg)
    b.bucket("outside")
    return json.loads(b.scan().model_dump_json())


def test_trim_keeps_scope_and_stubs_references() -> None:
    doc = two_vpcs()
    out = trim(doc, ["vpc-a"])
    snap = Snapshot.model_validate(out)
    assert check_integrity(snap).errors == []
    assert snap.metadata.scope.trimmed is True
    by_id = {n.id: n for n in snap.nodes}
    stubs = [n for n in snap.nodes if n.out_of_scope]
    assert [n.id.rsplit("/", 1)[-1] for n in stubs] == ["i-b"]  # referenced by the TG target
    stub = stubs[0]
    assert stub.containment.parent not in by_id  # its subnet was cut away (Q-018)
    assert not [n for n in snap.nodes if n.containment.parent == stub.id]
    names = {n.name for n in snap.nodes if not n.out_of_scope}
    assert "outside" not in names and "vpc-b" not in names and "subnet-b" not in names
    assert {n.type.value for n in snap.nodes} >= {"account", "region", "vpc", "subnet"}


def test_trim_unknown_vpc() -> None:
    with pytest.raises(TrimError, match="vpc-x"):
        trim(two_vpcs(), ["vpc-x"])


def test_untrimmed_stub_still_invalid() -> None:
    out = trim(two_vpcs(), ["vpc-a"])
    out["metadata"]["scope"]["trimmed"] = False
    codes = {e.split(" ", 1)[0] for e in check_integrity(Snapshot.model_validate(out)).errors}
    assert "E7" in codes
