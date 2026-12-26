"""Phase 2a-2: rules, findings, confidence, coverage (SPEC §7.1, §7.2, §7.8-§7.10, T45)."""

from __future__ import annotations

import json
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from infraviz.analyze import analyze
from infraviz.analyze.confidence import ConfidenceInput, assess
from infraviz.analyze.context import AnalysisContext
from infraviz.analyze.rules import run_rules
from infraviz.analyze.rules.base import Draft, ProducesViolation, RuleSpec
from infraviz.analyze.rules.paths_common import path_drafts
from infraviz.schema.enums import Category, DecisionBasis, ExposureType, NodeType, Severity
from infraviz.schema.integrity import check_integrity
from infraviz.schema.models import Finding, Path, Snapshot
from worlds import ALLOW_ALL, B, R, assert_golden, ingress, nacl_entry, route

OFF = {"bpa": False, "ipa": False, "bpp": False, "rpb": False}
ON = {"bpa": True, "ipa": True, "bpp": True, "rpb": True}


def run(b: B, name: str | None = None) -> Snapshot:
    snap, _ = analyze(b.scan())
    assert check_integrity(snap).errors == []
    if name:
        assert_golden(name, snap)
    return snap


def by_rule(snap: Snapshot, rule: str) -> list[Finding]:
    return [f for f in snap.findings if f.rule_id == rule]


def coverage(snap: Snapshot, rule: str, region: str | None = R) -> Any:
    return next(c for c in snap.analysis_coverage if c.rule_id == rule and c.region == region)


def public_ec2(port: int = 22, public_ip: str | None = "198.51.100.7") -> B:
    b = B().vpc().igw().subnet("subnet-a", cidr="10.0.1.0/24")
    b.rt("rtb-a", [route("0.0.0.0/0", GatewayId="igw-1")], ["subnet-a"], main=True)
    b.nacl("acl-1", ["subnet-a"], default=True)
    b.sg("sg-1", [ingress("tcp", port, port, "0.0.0.0/0")])
    kw = {"public_ip": public_ip} if public_ip else {}
    b.instance("i-1", [("eni-1", "subnet-a", "10.0.1.10", ["sg-1"])], **kw)
    return b


# ----------------------------------------------------------------------------- NET-001 / NET-004


def test_net001_ssh_exposure_is_high() -> None:
    snap = run(public_ec2(22), "F-NET001")
    (f,) = by_rule(snap, "NET-001")
    assert (f.category.value, f.severity.value) == ("configuration_exposure", "high")
    assert f.decision.basis.value == "all_hops_pass" and f.decision.unknown_hops == []
    assert any("OS firewalls" in lim for lim in f.limitations)
    assert f.path_id in {p.id for p in snap.paths}
    assert "NET-004" in {x.rule_id for x in snap.findings}
    (sg,) = by_rule(snap, "NET-004")
    assert sg.severity.value == "high"  # attached to an ENI with a public address


def test_net001_web_port_is_medium_and_private_instance_has_none() -> None:
    assert by_rule(run(public_ec2(443)), "NET-001")[0].severity.value == "medium"
    snap = run(public_ec2(22, public_ip=None))
    assert by_rule(snap, "NET-001") == []
    (sg,) = by_rule(snap, "NET-004")
    assert sg.severity.value == "medium"  # attached, but no public address


def test_net001_unknown_ports_become_potential_one_level_lower() -> None:
    b = public_ec2(22)
    b.w.data[("ec2", R, "DescribeNetworkAcls")] = []
    b.nacl(
        "acl-1",
        ["subnet-a"],
        [
            nacl_entry(100, "allow"),
            nacl_entry(100, "allow", egress=True, proto="6", ports=(32768, 60999)),
        ],
    )
    snap = run(b, "F-NET001-POTENTIAL")
    (f,) = by_rule(snap, "NET-001")
    assert (f.category.value, f.severity.value) == ("potential_exposure", "medium")
    assert f.decision.unknown_hops == ["nacl_return"]
    assert "CONF-UNKNOWN-1" in f.decision.confidence_rules_applied


def test_net004_unattached_is_info_and_net005_icmp() -> None:
    b = (
        B()
        .vpc()
        .sg(
            "sg-idle",
            [ingress("tcp", 3389, 3389, "0.0.0.0/0"), ingress("icmp", -1, -1, "0.0.0.0/0")],
        )
    )
    snap = run(b)
    assert [f.severity.value for f in by_rule(snap, "NET-004")] == ["info"]
    assert [f.severity.value for f in by_rule(snap, "NET-005")] == ["info"]
    assert (
        by_rule(run(B().vpc().sg("sg-ok", [ingress("tcp", 443, 443, "0.0.0.0/0")])), "NET-004")
        == []
    )


# ----------------------------------------------------------------------------- NET-002 / NET-006


def lb_world(deny_az: str | None = None, sg_app: str = "sg-lb") -> tuple[B, str]:
    b = B().vpc().igw()
    for i, az in enumerate("ac"):
        b.subnet(f"subnet-{az}", az=az, cidr=f"10.0.{i + 1}.0/24")
    b.subnet("subnet-app", az="a", cidr="10.0.100.0/24")
    b.rt("rtb-pub", [route("0.0.0.0/0", GatewayId="igw-1")], ["subnet-a", "subnet-c"], main=True)
    b.rt("rtb-app", [], ["subnet-app"])
    b.nacl("acl-1", ["subnet-a", "subnet-app"] + ([] if deny_az else ["subnet-c"]), default=True)
    if deny_az:
        b.nacl(
            "acl-deny",
            ["subnet-c"],
            [nacl_entry(50, "deny", proto="6", ports=(443, 443)), *ALLOW_ALL],
        )
    b.sg("sg-lb", [ingress("tcp", 443, 443, "0.0.0.0/0")])
    b.sg("sg-app", [ingress("tcp", 8080, 8080, sg_app)])
    b.instance("i-app", [("eni-app", "subnet-app", "10.0.100.10", ["sg-app"])])
    lb = b.lb("front", ["subnet-a", "subnet-c"], ["sg-lb"])
    tg = b.tg("app", port=8080, targets=[{"Id": "i-app", "Port": 8080}])
    b.listener(lb, 443, "HTTPS", tg)
    return b, lb


def test_net002_one_finding_per_listener_and_family() -> None:
    b, lb = lb_world()
    snap = run(b, "F-NET002")
    (f,) = by_rule(snap, "NET-002")
    assert (f.category.value, f.severity.value) == ("configuration_exposure", "low")
    assert lb in f.resource_ids and len(f.resource_ids) == 2  # LB + reached target
    assert by_rule(snap, "NET-006") == []


def test_net002_frontend_only_is_info() -> None:
    b, _ = lb_world(sg_app="sg-nobody")  # targets unreachable from the LB
    (f,) = by_rule(run(b), "NET-002")
    assert f.severity.value == "info"


def test_net006_az_mismatch() -> None:
    b, lb = lb_world(deny_az="c")
    snap = run(b, "F-NET006")
    (f,) = by_rule(snap, "NET-006")
    assert (f.category.value, f.exposure_type.value) == (
        "configuration_risk",
        "network_reachability",
    )
    assert f.resource_ids == [lb]
    assert len(by_rule(snap, "NET-002")) == 1


# ----------------------------------------------------------------------------- NET-003 / NET-007


def rds_world(public: bool, subnets: list[str], secondary: str | None = None) -> B:
    b = B().vpc().igw()
    b.subnet("subnet-pub", az="a", cidr="10.0.1.0/24").subnet(
        "subnet-priv", az="a", cidr="10.0.2.0/24"
    )
    b.subnet("subnet-c", az="c", cidr="10.0.4.0/24")
    b.rt("rtb-pub", [route("0.0.0.0/0", GatewayId="igw-1")], ["subnet-pub", "subnet-c"])
    b.rt("rtb-main", [], main=True)
    b.nacl("acl-1", ["subnet-pub", "subnet-priv", "subnet-c"], default=True)
    b.sg("sg-db", [ingress("tcp", 5432, 5432, "0.0.0.0/0")])
    b.rds(
        "db", "a", subnets, ["sg-db"], public=public, multi_az=bool(secondary), secondary=secondary
    )
    return b


def test_net003_public_rds_is_high_with_derived_confidence() -> None:
    snap = run(rds_world(True, ["subnet-pub", "subnet-c"]), "F-NET003")
    (f,) = by_rule(snap, "NET-003")
    assert (f.category.value, f.severity.value, f.confidence.value) == (
        "configuration_exposure",
        "high",
        "medium",
    )
    assert "CONF-DERIVED-EVIDENCE" in f.decision.confidence_rules_applied
    assert by_rule(run(rds_world(False, ["subnet-pub", "subnet-c"])), "NET-003") == []


def test_net007_failover_changes_exposure() -> None:
    snap = run(rds_world(True, ["subnet-priv", "subnet-c"], secondary="c"))
    (f,) = by_rule(snap, "NET-007")
    assert f.description == "primary AZ: blocked; standby AZ: reachable_by_config"
    assert by_rule(snap, "NET-003") == []


# ----------------------------------------------------------------------------- S3 (T24 analysis)


def test_t24_s3_rules() -> None:
    b = B()
    b.bucket("private-off", pab=OFF, public_policy=False)
    b.bucket("public-off", pab=OFF, public_policy=True)
    b.bucket("public-restricted", pab={**OFF, "rpb": True}, public_policy=True)
    b.bucket("acl-public", pab=OFF, acl_public=True)
    b.bucket("all-on", pab=ON, public_policy=True, acl_public=True)
    snap = run(b, "F-T24")
    s1 = {f.resource_ids[0].rsplit(":", 1)[-1] for f in by_rule(snap, "S3-001")}
    assert s1 == {"private-off", "public-off", "public-restricted", "acl-public"}
    s2 = {
        (f.resource_ids[0].rsplit(":", 1)[-1], f.category.value, f.decision.basis.value)
        for f in by_rule(snap, "S3-002")
    }
    assert s2 == {
        ("public-off", "configuration_exposure", "policy_status_public"),
        ("acl-public", "configuration_exposure", "acl_public_grant"),
    }
    assert all("KMS" in f.limitations[0] for f in by_rule(snap, "S3-002"))


def test_s3_account_bpa_covers_buckets_and_unknown_becomes_potential() -> None:
    b = B()
    b.bucket("public-off", pab=OFF, public_policy=True)
    b.w.failures.pop(("s3control", None, "GetPublicAccessBlock", None))
    b.w.put(
        "s3control",
        None,
        "GetPublicAccessBlock",
        {
            "PublicAccessBlockConfiguration": {
                "BlockPublicAcls": True,
                "IgnorePublicAcls": True,
                "BlockPublicPolicy": True,
                "RestrictPublicBuckets": True,
            }
        },
    )
    snap = run(b)
    assert by_rule(snap, "S3-001") == [] and by_rule(snap, "S3-002") == []

    b = B()
    b.bucket("unknown", pab=OFF, public_policy=True)
    b.w.failures.pop(("s3control", None, "GetPublicAccessBlock", None))
    b.w.fail("s3control", None, "GetPublicAccessBlock", "AccessDenied")
    snap = run(b)
    assert coverage(snap, "S3-002").status.value == "not_evaluated"  # account BPA failed
    assert by_rule(snap, "S3-002") == []


# ----------------------------------------------------------------------------- T45 + engine


def test_t45_failed_operation_skips_rule_and_ids_are_stable() -> None:
    b = rds_world(True, ["subnet-pub", "subnet-c"])
    b.w.fail("ec2", R, "DescribeNetworkAcls", "AccessDenied")
    snap = run(b, "F-T45")
    cov = coverage(snap, "NET-003")
    assert (cov.status.value, cov.reason_code.value) == (
        "not_evaluated",
        "required_operation_failed",
    )
    assert "ec2:DescribeNetworkAcls" in cov.detail
    assert by_rule(snap, "NET-003") == []

    scanned = public_ec2(22).scan()
    first = [f.id for f in analyze(scanned)[0].findings]
    second = [f.id for f in analyze(scanned)[0].findings]
    assert first == second and len(first) == len(set(first)) > 0


def test_t45_partial_operation_lowers_confidence() -> None:
    b = public_ec2(22)
    b.instance("i-2", [("eni-2", "subnet-a", "10.0.1.11", ["sg-1"])])
    b.w.page_size = 1
    b.w.fail("ec2", R, "DescribeInstances", "InternalError", 500, page=2)
    snap = run(b)
    assert coverage(snap, "NET-001").status.value == "partially_evaluated"
    (f,) = by_rule(snap, "NET-001")
    assert "CONF-PARTIAL-COLLECTION" in f.decision.confidence_rules_applied


class _Rogue:
    spec = RuleSpec(
        "TEST-ROGUE",
        1,
        "emits an undeclared combination",
        (),
        (),
        (),
        ((Category.CONFIGURATION_RISK, ExposureType.NONE),),
        (),
    )

    def evaluate(self, ctx: AnalysisContext) -> list[Draft]:
        node = next(n for n in ctx.nodes.values() if n.type == NodeType.ACCOUNT)
        return [
            Draft(
                Category.CONFIGURATION_EXPOSURE,
                ExposureType.NONE,
                Severity.LOW,
                [node.id],
                "rogue",
                DecisionBasis.SINGLE_SETTING,
                None,
            )
        ]


def test_t45_produces_violation_fails() -> None:
    ctx = AnalysisContext.build(B().scan())
    with pytest.raises(ProducesViolation):
        run_rules(ctx, [], rules=(_Rogue(),))


def test_fixed_scope_and_notes_in_coverage() -> None:
    b = public_ec2(22)
    b.w.data[("ec2", R, "DescribeSecurityGroups")][0]["IpPermissions"].append(
        ingress("50", None, None, "0.0.0.0/0")
    )
    snap = run(b)
    fixed = [
        c for c in snap.analysis_coverage if c.reason_code and c.reason_code.value == "fixed_scope"
    ]
    assert len(fixed) >= 10 and all(c.status.value == "not_evaluated" for c in fixed)
    net1 = coverage(snap, "NET-001")
    assert net1.reason_code.value == "unsupported_protocol" and "protocol 50" in net1.detail


# ----------------------------------------------------------------------------- confidence table


@pytest.mark.parametrize(
    ("inp", "expected", "rule"),
    [
        (ConfidenceInput(), "high", None),
        (ConfidenceInput(derived_decisive_evidence=True), "medium", "CONF-DERIVED-EVIDENCE"),
        (ConfidenceInput(unknown_hops=1), "medium", "CONF-UNKNOWN-1"),
        (ConfidenceInput(unknown_hops=2), "low", "CONF-UNKNOWN-N"),
        (ConfidenceInput(partial_collection=True), "medium", "CONF-PARTIAL-COLLECTION"),
        (ConfidenceInput(appliance_route=True), "low", "CONF-APPLIANCE-ROUTE"),
        (ConfidenceInput(trimmed=True), "low", "CONF-TRIMMED"),
        (ConfidenceInput(unverified=True), "medium", "CONF-UNVERIFIED"),
        (ConfidenceInput(attribute_unknown=True), "medium", "CONF-ATTRIBUTE-UNKNOWN"),
        (ConfidenceInput(derived_decisive_evidence=True, trimmed=True), "low", None),
    ],
)
def test_confidence_rule_table(inp: ConfidenceInput, expected: str, rule: str | None) -> None:
    level, applied = assess(inp)
    assert level.value == expected
    if rule:
        assert applied == [rule]


def test_appliance_route_lowers_finding_confidence() -> None:
    b = public_ec2(22)
    b.instance("i-fw", [("eni-fw", "subnet-a", "10.0.1.5", [])])
    b.w.data[("ec2", R, "DescribeRouteTables")][0]["Routes"].append(
        route("10.9.0.0/16", NetworkInterfaceId="eni-fw")
    )
    (f,) = by_rule(run(b), "NET-001")
    assert f.confidence.value == "low"
    assert "CONF-APPLIANCE-ROUTE" in f.decision.confidence_rules_applied


# ----------------------------------------------------------------------------- property


RESULT = st.sampled_from(["pass", "fail", "unknown", "not_applicable"])


@st.composite
def random_path(draw: st.DrawFn) -> Path:
    lo, hi = 0, 100
    hops = []
    for seq in range(1, draw(st.integers(1, 5)) + 1):
        cuts = sorted(set(draw(st.lists(st.integers(lo + 1, hi), max_size=4))))
        points = [lo, *cuts, hi + 1]
        hops.append(
            {
                "seq": seq,
                "hop": f"h{seq}",
                "node": None,
                "segments": [
                    {"port_range": [a, b - 1], "result": draw(RESULT)}
                    for a, b in zip(points, points[1:], strict=False)
                ],
            }
        )
    from infraviz.analyze.segments import Segment, compose, verdict
    from infraviz.schema.enums import HopResult

    composed = compose(
        lo,
        hi,
        [
            [
                Segment(s["port_range"][0], s["port_range"][1], HopResult(s["result"]))
                for s in h["segments"]
            ]
            for h in hops
        ],
    )
    return Path.model_validate(
        {
            "id": "path:internet_inbound:x",
            "path_type": "internet_inbound",
            "planner": "ec2_inbound",
            "source": {"kind": "internet", "family": "ipv4"},
            "destination": {"kind": "node", "node": "n"},
            "protocol": "tcp",
            "segments": [{"port_range": [s.lo, s.hi], "verdict": s.result.value} for s in composed],
            "hops": hops,
            "verdict": verdict(composed).value,
        }
    )


_EMPTY_CTX: list[AnalysisContext] = []


def _empty_ctx() -> AnalysisContext:
    if not _EMPTY_CTX:
        _EMPTY_CTX.append(AnalysisContext.build(B().scan()))
    return _EMPTY_CTX[0]


@settings(max_examples=300)
@given(random_path())
def test_exposure_only_without_unknown_hops(path: Path) -> None:
    for d in path_drafts(_empty_ctx(), path, ["n"], lambda _r: Severity.LOW, "x"):
        if d.category == Category.CONFIGURATION_EXPOSURE:
            assert d.unknown_hops == []
            exposed = [
                (a, b)
                for a, b in [
                    (s.port_range[0], s.port_range[1])
                    for s in path.segments
                    if s.verdict.value == "pass"
                ]
            ]
            for lo, hi in exposed:
                for h in path.hops:
                    for s in h.segments:
                        if s.port_range[0] <= hi and s.port_range[1] >= lo:
                            assert s.result.value in ("pass", "not_applicable")


def test_findings_round_trip_and_redact(tmp_path: Any) -> None:
    from infraviz.redact import redact
    from infraviz.schema.enums import RedactionLevel

    snap = run(public_ec2(22))
    doc = json.loads(snap.model_dump_json())
    out = Snapshot.model_validate(redact(doc, RedactionLevel.STRICT, bytes(32)))
    assert check_integrity(out).errors == []
    assert "123456789012" not in json.dumps(json.loads(out.model_dump_json())["findings"])
