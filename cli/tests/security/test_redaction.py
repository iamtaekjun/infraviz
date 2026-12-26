"""SPEC §9.4 redaction: residual strings per level, strict remapping (T43), salt files (T44)."""

from __future__ import annotations

import ipaddress
import json
import os
from pathlib import Path
from typing import Any

import pytest

from infraviz.redact import (
    RedactionError,
    SaltFileError,
    check_diff_compatible,
    fingerprint,
    init_salt_file,
    read_salt_file,
    redact,
)
from infraviz.schema.enums import RedactionLevel as L
from infraviz.schema.integrity import check_integrity
from infraviz.schema.models import Snapshot
from worlds import ACCOUNT, B, ingress, route

SALT = bytes(range(32))
OTHER_SALT = bytes(range(1, 33))


def marked_world() -> B:
    """Every value class in the §9.4 table carries a recognisable marker."""
    b = B().vpc("vpc-0a1", "10.20.0.0/16", ipv6="2600:1f18:aa00::/56", name="markervpc")
    b.subnet(
        "subnet-pria",
        "vpc-0a1",
        "a",
        "10.20.10.0/24",
        ipv6="2600:1f18:aa00:1::/64",
        name="markersubnet",
    )
    b.subnet("subnet-puba", "vpc-0a1", "c", "10.20.0.0/24", name="markerpublic")
    b.igw("igw-01", "vpc-0a1").nat(
        "nat-01", "subnet-puba", public_ip="203.0.113.10", private_ip="10.20.0.15"
    )
    b.rt(
        "rtb-main",
        [
            route("0.0.0.0/0", GatewayId="igw-01"),
            route("192.168.77.0/24", TransitGatewayId="tgw-markertgw"),
        ],
        vpc="vpc-0a1",
        main=True,
    )
    b.nacl("acl-1", ["subnet-pria", "subnet-puba"], vpc="vpc-0a1", default=True)
    b.sg(
        "sg-web",
        [ingress("tcp", 443, 443, "0.0.0.0/0", "198.51.100.0/24", "192.168.77.0/24")],
        vpc="vpc-0a1",
        name="markersg",
    )
    b.instance(
        "i-web1",
        [("eni-web1", "subnet-pria", "10.20.10.21", ["sg-web"])],
        name="markerinstance",
        public_ip="198.51.100.7",
        ipv6=["2600:1f18:aa00:1::21"],
    )
    b.w.data[("ec2", b.r, "DescribeInstances")][0]["Instances"][0]["Tags"] += [
        {"Key": "Env", "Value": "markerenv"},
        {"Key": "Owner", "Value": "markerowner"},
    ]
    tg = b.tg("markertg", port=8080, vpc="vpc-0a1", targets=[{"Id": "i-web1", "Port": 8080}])
    lb = b.lb("markerlb", ["subnet-pria", "subnet-puba"], ["sg-web"], vpc="vpc-0a1")
    b.w.data[("elbv2", b.r, "DescribeLoadBalancers")][0]["DNSName"] = "markerdns.elb.example"
    b.listener(
        lb,
        443,
        "HTTPS",
        tg,
        rules=[
            {
                "RuleArn": (
                    "arn:aws:elasticloadbalancing:x:123456789012:listener-rule/app/markerlb/1/r1"
                ),
                "Priority": "10",
                "Conditions": [
                    {"Field": "host-header", "Values": ["markerhost.example.com"]},
                    {"Field": "source-ip", "Values": ["198.51.100.0/24"]},
                ],
                "Actions": [{"Type": "forward", "Order": 1, "TargetGroupArn": tg}],
            }
        ],
    )
    b.rds("markerdb", "a", ["subnet-pria", "subnet-puba"], ["sg-web"], vpc="vpc-0a1")
    b.lambda_fn("markerfn", env={"A": "1"})
    b.bucket("markerbucket")
    return b


@pytest.fixture(scope="module")
def doc() -> dict[str, Any]:
    return json.loads(marked_world().scan().model_dump_json())


# value class -> (markers, first level at which they must be gone; None = never removed)
TABLE: dict[str, tuple[list[str], L | None]] = {
    "account id": ([ACCOUNT], L.BASIC),
    "default routes": (["0.0.0.0/0"], None),
    "public addresses": (
        ["203.0.113.10", "198.51.100.7", "198.51.100.0/24", "2600:1f18:aa00:1::21"],
        L.BASIC,
    ),
    "dns names": (["markerdns", "markerhost"], L.STANDARD),
    "bucket names": (["markerbucket"], L.STANDARD),
    "other tag values": (["markerowner"], L.STANDARD),
    "Name and Env tag values": (["markerenv"], L.STRICT),
    "resource names": (
        [
            "markerinstance",
            "markersubnet",
            "markervpc",
            "markersg",
            "markertg",
            "markerlb",
            "markerdb",
            "markerfn",
        ],
        L.STRICT,
    ),
    "resource ids": (
        [
            "vpc-0a1",
            "subnet-pria",
            "i-web1",
            "eni-web1",
            "sg-web",
            "igw-01",
            "rtb-main",
            "tgw-markertgw",
        ],
        L.STRICT,
    ),
    "private addresses in VPC": (["10.20.10.21", "10.20.0.0/16", "10.20.10.0/24"], L.STRICT),
    "private ranges outside VPCs": (["192.168.77.0/24"], L.STRICT),
}
ORDER = [L.NONE, L.BASIC, L.STANDARD, L.STRICT]


@pytest.mark.parametrize("level", ORDER)
def test_residual_strings_per_level(doc: dict[str, Any], level: L) -> None:
    text = json.dumps(redact(doc, level, SALT))
    for label, (markers, gone_from) in TABLE.items():
        removed = gone_from is not None and ORDER.index(level) >= ORDER.index(gone_from)
        for m in markers:
            assert (m not in text) == removed, f"{level.value}: {label} {m!r} removed={removed}"


@pytest.mark.parametrize("level", ORDER)
def test_redacted_snapshot_is_valid(doc: dict[str, Any], level: L) -> None:
    snap = Snapshot.model_validate(redact(doc, level, SALT))
    assert check_integrity(snap).errors == []
    assert len(snap.nodes) == len(doc["nodes"])
    assert len(snap.relationships) == len(doc["relationships"])
    assert snap.metadata.redaction.level == level
    assert (snap.metadata.redaction.salt_fingerprint is None) == (level == L.NONE)


def test_input_is_not_modified(doc: dict[str, Any]) -> None:
    before = json.dumps(doc, sort_keys=True)
    redact(doc, L.STRICT, SALT)
    assert json.dumps(doc, sort_keys=True) == before


def test_pseudonyms_depend_on_salt_only(doc: dict[str, Any]) -> None:
    a, b = redact(doc, L.STRICT, SALT), redact(doc, L.STRICT, SALT)
    assert a == b
    c = redact(doc, L.STRICT, OTHER_SALT)
    assert {n["id"] for n in a["nodes"]} != {n["id"] for n in c["nodes"]}


def test_strict_removes_env_var_count(doc: dict[str, Any]) -> None:
    fn = next(n for n in redact(doc, L.STRICT, SALT)["nodes"] if n["type"] == "lambda_function")
    assert fn["properties"]["env_var_count"] is None
    fn = next(n for n in redact(doc, L.STANDARD, SALT)["nodes"] if n["type"] == "lambda_function")
    assert fn["properties"]["env_var_count"] == 1


def test_salt_never_written(doc: dict[str, Any]) -> None:
    text = json.dumps(redact(doc, L.STRICT, SALT))
    assert SALT.hex() not in text and fingerprint(SALT) in text


# ----------------------------------------------------------------------------- T43


def _net(value: str) -> ipaddress.IPv4Network | ipaddress.IPv6Network:
    return ipaddress.ip_network(value, strict=False)


def test_t43_strict_keeps_subnets_inside_vpc_blocks(doc: dict[str, Any]) -> None:
    out = redact(doc, L.STRICT, SALT)
    nodes = {n["id"]: n for n in out["nodes"]}
    vpc = next(n for n in out["nodes"] if n["type"] == "vpc")
    (v4,), (v6,) = vpc["properties"]["cidr_ipv4_blocks"], vpc["properties"]["cidr_ipv6_blocks"]
    assert _net(v4).prefixlen == 16 and _net(v4).subnet_of(_net("10.0.0.0/8"))
    assert _net(v6).subnet_of(_net("fd00::/8"))
    for n in out["nodes"]:
        if n["type"] == "subnet":
            assert _net(n["properties"]["cidr_ipv4"]).subnet_of(_net(v4))
            for c in n["properties"]["cidr_ipv6"]:
                assert _net(c).subnet_of(_net(v6))
        if n["type"] == "eni":
            subnet = nodes[n["containment"]["parent"]]
            for ip in n["properties"]["private_ipv4s"]:
                assert _net(ip).subnet_of(_net(subnet["properties"]["cidr_ipv4"]))
            for ip in n["properties"]["ipv6_addresses"]:
                assert _net(ip).subnet_of(_net(subnet["properties"]["cidr_ipv6"][0]))


def test_t43_default_routes_survive_every_level(doc: dict[str, Any]) -> None:
    for level in ORDER:
        sg = next(n for n in redact(doc, level, SALT)["nodes"] if n["type"] == "security_group")
        values = [s["value"] for s in sg["properties"]["ingress"][0]["sources"]]
        assert "0.0.0.0/0" in values


def test_t43_overlapping_vpc_cidrs_are_noted() -> None:
    b = B().vpc("vpc-1", "10.0.0.0/16").vpc("vpc-2", "10.0.0.0/16")
    b.subnet("subnet-1", "vpc-1", cidr="10.0.1.0/24").subnet(
        "subnet-2", "vpc-2", cidr="10.0.1.0/24"
    )
    out = redact(json.loads(b.scan().model_dump_json()), L.STRICT, SALT)
    assert out["metadata"]["redaction"]["notes"] == ["overlapping_vpc_cidrs_hidden"]
    subnets = [n["properties"]["cidr_ipv4"] for n in out["nodes"] if n["type"] == "subnet"]
    assert len(set(subnets)) == 2  # same original range, different synthetic blocks
    blocks = [n["properties"]["cidr_ipv4_blocks"][0] for n in out["nodes"] if n["type"] == "vpc"]
    assert not _net(blocks[0]).overlaps(_net(blocks[1]))


def test_t43_pool_exhaustion_fails_loudly() -> None:
    b = B()
    for i in range(3):
        b.vpc(f"vpc-{i}", f"{10 + i}.0.0.0/8")  # three /8 blocks cannot fit 10/8 + 172.16/12 + ...
    with pytest.raises(RedactionError):
        redact(json.loads(b.scan().model_dump_json()), L.STRICT, SALT)


def test_t43_diff_refuses_different_fingerprints(doc: dict[str, Any]) -> None:
    a, b = redact(doc, L.STRICT, SALT), redact(doc, L.STRICT, OTHER_SALT)
    with pytest.raises(RedactionError, match="redacted differently"):
        check_diff_compatible(a, b)
    with pytest.raises(RedactionError):
        check_diff_compatible(redact(doc, L.BASIC, SALT), a)
    check_diff_compatible(a, redact(doc, L.STRICT, SALT))
    check_diff_compatible(doc, doc)


# ----------------------------------------------------------------------------- T44


def test_t44_salt_init_and_read(tmp_path: Path) -> None:
    path = tmp_path / "salt"
    init_salt_file(path)
    assert os.stat(path).st_mode & 0o777 == 0o600
    assert len(read_salt_file(path)) == 32


def test_t44_init_refuses_existing_path(tmp_path: Path) -> None:
    path = tmp_path / "salt"
    path.write_text("keep me")
    with pytest.raises(SaltFileError, match="already exists"):
        init_salt_file(path)
    assert path.read_text() == "keep me"


def test_t44_rejects_group_readable(tmp_path: Path) -> None:
    path = tmp_path / "salt"
    init_salt_file(path)
    path.chmod(0o644)
    with pytest.raises(SaltFileError, match="chmod 600"):
        read_salt_file(path)


def test_t44_rejects_symlink(tmp_path: Path) -> None:
    real = tmp_path / "real"
    init_salt_file(real)
    link = tmp_path / "link"
    link.symlink_to(real)
    with pytest.raises(SaltFileError, match="symbolic link"):
        read_salt_file(link)


def test_t44_rejects_other_owner(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "salt"
    init_salt_file(path)
    monkeypatch.setattr(os, "getuid", lambda: os.stat(path).st_uid + 1)
    with pytest.raises(SaltFileError, match="another user"):
        read_salt_file(path)


def test_t44_rejects_writable_parent(tmp_path: Path) -> None:
    d = tmp_path / "shared"
    d.mkdir()
    path = d / "salt"
    init_salt_file(path)
    d.chmod(0o777)
    with pytest.raises(SaltFileError, match="writable"):
        read_salt_file(path)


def test_t44_rejects_malformed(tmp_path: Path) -> None:
    path = tmp_path / "salt"
    path.write_text("not a salt\n")
    path.chmod(0o600)
    with pytest.raises(SaltFileError, match="not an infraviz salt"):
        read_salt_file(path)


# ----------------------------------------------------------------------------- with analysis


@pytest.fixture(scope="module")
def analyzed() -> dict[str, Any]:
    from infraviz.analyze import analyze

    snap, _ = analyze(marked_world().scan())
    assert snap.paths, "the marked world must produce paths"
    return json.loads(snap.model_dump_json())


@pytest.mark.parametrize("level", ORDER)
def test_residual_strings_with_paths(analyzed: dict[str, Any], level: L) -> None:
    out = redact(analyzed, level, SALT)
    assert check_integrity(Snapshot.model_validate(out)).errors == []
    text = json.dumps(out["paths"])
    for label, (markers, gone_from) in TABLE.items():
        if gone_from is None or ORDER.index(level) < ORDER.index(gone_from):
            continue
        for m in markers:
            assert m not in text, f"{level.value}: {label} {m!r} left in paths"


def test_t43_strict_moves_the_most_common_vpc_range() -> None:
    # Sequential allocation from the start of 10/8 mapped a VPC at 10.0.0.0/16 onto itself,
    # so strict left the real range in place. The start is now drawn from the salt and a block
    # is never mapped onto its own range.
    b = B().vpc("vpc-1", "10.0.0.0/16").subnet("subnet-1", "vpc-1", cidr="10.0.5.0/24")
    doc = json.loads(b.scan().model_dump_json())
    for salt in (SALT, OTHER_SALT):
        out = redact(doc, L.STRICT, salt)
        vpc = next(n for n in out["nodes"] if n["type"] == "vpc")
        subnet = next(n for n in out["nodes"] if n["type"] == "subnet")
        assert vpc["properties"]["cidr_ipv4_blocks"] != ["10.0.0.0/16"]
        assert subnet["properties"]["cidr_ipv4"] != "10.0.5.0/24"
        assert _net(subnet["properties"]["cidr_ipv4"]).subnet_of(
            _net(vpc["properties"]["cidr_ipv4_blocks"][0])
        )
    # The same salt gives the same mapping (diff needs this); another salt gives another.
    first = redact(doc, L.STRICT, SALT)
    again = redact(doc, L.STRICT, SALT)
    other = redact(doc, L.STRICT, OTHER_SALT)

    def block(d: dict[str, Any]) -> list[str]:
        return next(n for n in d["nodes"] if n["type"] == "vpc")["properties"]["cidr_ipv4_blocks"]

    assert block(first) == block(again)
    assert block(first) != block(other)
