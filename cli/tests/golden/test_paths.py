"""SPEC §10.2 path scenarios for Phase 2a-1 (T02, T03, T07, T11, T28-T38).

Each test asserts the verification points; the whole path output is pinned with a golden file.
"""

from __future__ import annotations

import json
from typing import Any

from infraviz.analyze import analyze
from infraviz.schema.integrity import check_integrity
from infraviz.schema.models import Path, Snapshot
from worlds import ALLOW_ALL, ALLOW_ALL_V6, B, R, assert_golden, ingress, nacl_entry, route

ACC = "123456789012"
ENI = lambda s: f"arn:aws:ec2:{R}:{ACC}:network-interface/{s}"  # noqa: E731
INSTANCE = lambda s: f"arn:aws:ec2:{R}:{ACC}:instance/{s}"  # noqa: E731


def run(b: B, name: str) -> Snapshot:
    snap, _ = analyze(b.scan())
    assert check_integrity(snap).errors == []
    assert_golden(name, snap)
    return snap


def paths(snap: Snapshot, **match: Any) -> list[Path]:
    out = []
    for p in snap.paths:
        attrs = {
            "planner": p.planner,
            "family": p.source.family.value if p.source.family else None,
            "protocol": p.protocol.value,
            "dest": p.destination.node,
            "az": p.via.az,
            "port": p.segments[0].port_range[0] if p.segments else None,
        }
        if all(attrs.get(k) == v for k, v in match.items()):
            out.append(p)
    return out


def hop(p: Path, name: str) -> Any:
    return next(h for h in p.hops if h.hop == name)


def results(p: Path, name: str) -> list[tuple[int, int, str]]:
    return [(s.port_range[0], s.port_range[1], s.result.value) for s in hop(p, name).segments]


def public_world(ipv6: bool = False) -> B:
    b = B().vpc(ipv6="2600:1f18::/56" if ipv6 else None).igw()
    b.subnet("subnet-a", cidr="10.0.1.0/24", ipv6="2600:1f18::/64" if ipv6 else None)
    b.nacl("acl-1", ["subnet-a"], ALLOW_ALL_V6 if ipv6 else ALLOW_ALL, default=True)
    return b


# ----------------------------------------------------------------------------- EC2


def test_t02_ipv6_inbound_via_igw_while_ipv4_uses_nat() -> None:
    b = public_world(ipv6=True).nat("nat-1", "subnet-a")
    b.rt(
        "rtb-a",
        [route("0.0.0.0/0", NatGatewayId="nat-1"), route("::/0", GatewayId="igw-1")],
        ["subnet-a"],
        main=True,
    )
    b.sg("sg-1", [ingress("tcp", 443, 443, "0.0.0.0/0", "::/0")])
    b.instance("i-1", [("eni-1", "subnet-a", "10.0.1.10", ["sg-1"])], ipv6=["2600:1f18::10"])
    snap = run(b, "P-T02")
    (v6,) = paths(snap, planner="ec2_inbound", family="ipv6", protocol="tcp")
    assert v6.verdict.value == "reachable_by_config"
    assert results(v6, "route_to_internet") == [(443, 443, "pass")]
    (v4,) = paths(snap, planner="ec2_inbound", family="ipv4", protocol="tcp")
    assert results(v4, "route_to_internet") == [(443, 443, "fail")]
    assert results(v4, "public_address") == [(443, 443, "fail")]


def test_t03_ipv6_via_egress_only_gateway_is_blocked() -> None:
    b = public_world(ipv6=True).eigw()
    b.rt("rtb-a", [route("::/0", EgressOnlyInternetGatewayId="eigw-1")], ["subnet-a"], main=True)
    b.sg("sg-1", [ingress("tcp", 443, 443, "::/0")])
    b.instance("i-1", [("eni-1", "subnet-a", "10.0.1.10", ["sg-1"])], ipv6=["2600:1f18::10"])
    snap = run(b, "P-T03")
    (v6,) = paths(snap, planner="ec2_inbound", family="ipv6")
    assert results(v6, "route_to_internet") == [(443, 443, "fail")]
    assert v6.verdict.value == "blocked"


def test_t07_appliance_route_is_flagged_on_the_subnet() -> None:
    b = public_world().sg("sg-1", [ingress("tcp", 22, 22, "0.0.0.0/0")])
    b.instance("i-fw", [("eni-fw", "subnet-a", "10.0.1.5", ["sg-1"])])
    b.instance("i-1", [("eni-1", "subnet-a", "10.0.1.10", ["sg-1"])], public_ip="198.51.100.7")
    b.rt(
        "rtb-a",
        [route("0.0.0.0/0", GatewayId="igw-1"), route("10.9.0.0/16", NetworkInterfaceId="eni-fw")],
        ["subnet-a"],
        main=True,
    )
    snap = run(b, "P-T07")
    (p,) = paths(snap, planner="ec2_inbound", dest=INSTANCE("i-1"))
    subnet = next(n for n in snap.nodes if n.id == hop(p, "route_to_internet").node)
    assert subnet.properties.routing_summary.has_more_specific_routes_to_appliances
    assert (
        p.verdict.value == "reachable_by_config"
    )  # confidence drops in 2a-2 (CONF-APPLIANCE-ROUTE)


def test_t35_nacl_narrow_ranges_are_partial_not_decisive() -> None:
    b = public_world().subnet("subnet-b", cidr="10.0.2.0/24")
    b.rt("rtb-a", [route("0.0.0.0/0", GatewayId="igw-1")], ["subnet-a", "subnet-b"], main=True)
    b.w.data[("ec2", R, "DescribeNetworkAcls")] = []
    b.nacl(
        "acl-a",
        ["subnet-a"],
        [
            nacl_entry(50, "deny", "198.51.100.0/24"),
            nacl_entry(100, "allow"),
            nacl_entry(32767, "deny"),
            nacl_entry(100, "allow", egress=True),
        ],
    )
    b.nacl(
        "acl-b",
        ["subnet-b"],
        [
            nacl_entry(50, "allow", "198.51.100.0/24"),
            nacl_entry(100, "deny"),
            nacl_entry(100, "allow", egress=True),
        ],
    )
    b.sg("sg-1", [ingress("tcp", 22, 22, "0.0.0.0/0")])
    b.instance("i-a", [("eni-a", "subnet-a", "10.0.1.10", ["sg-1"])], public_ip="198.51.100.7")
    b.instance("i-b", [("eni-b", "subnet-b", "10.0.2.10", ["sg-1"])], public_ip="198.51.100.8")
    snap = run(b, "P-T35")
    (a,) = paths(snap, planner="ec2_inbound", dest=INSTANCE("i-a"))
    assert results(a, "nacl_inbound") == [(22, 22, "pass")]
    assert [r.model_dump() for r in hop(a, "nacl_inbound").partial_ranges] == [
        {"cidr": "198.51.100.0/24", "action": "deny", "rule_number": 50}
    ]
    (bb,) = paths(snap, planner="ec2_inbound", dest=INSTANCE("i-b"))
    assert results(bb, "nacl_inbound") == [(22, 22, "fail")]
    assert hop(bb, "nacl_inbound").partial_ranges[0].action.value == "allow"


def test_t36_nacl_port_window_splits_segments() -> None:
    b = public_world()
    b.w.data[("ec2", R, "DescribeNetworkAcls")] = []
    b.nacl(
        "acl-1",
        ["subnet-a"],
        [
            nacl_entry(100, "allow", proto="6", ports=(80, 443)),
            nacl_entry(32767, "deny"),
            nacl_entry(100, "allow", egress=True),
        ],
    )
    b.rt("rtb-a", [route("0.0.0.0/0", GatewayId="igw-1")], ["subnet-a"], main=True)
    b.sg("sg-1", [ingress("tcp", 0, 65535, "0.0.0.0/0")])
    b.instance("i-1", [("eni-1", "subnet-a", "10.0.1.10", ["sg-1"])], public_ip="198.51.100.7")
    snap = run(b, "P-T36")
    (p,) = paths(snap, planner="ec2_inbound", protocol="tcp")
    assert [(s.port_range, s.verdict.value) for s in p.segments] == [
        ([0, 79], "fail"),
        ([80, 443], "pass"),
        ([444, 65535], "fail"),
    ]
    assert p.verdict.value == "partially_reachable"


def test_t37_return_traffic_window_is_unknown() -> None:
    b = public_world()
    b.w.data[("ec2", R, "DescribeNetworkAcls")] = []
    b.nacl(
        "acl-1",
        ["subnet-a"],
        [
            nacl_entry(100, "allow"),
            nacl_entry(100, "allow", egress=True, proto="6", ports=(32768, 60999)),
            nacl_entry(32767, "deny", egress=True),
        ],
    )
    b.rt("rtb-a", [route("0.0.0.0/0", GatewayId="igw-1")], ["subnet-a"], main=True)
    b.sg("sg-1", [ingress("tcp", 443, 443, "0.0.0.0/0")])
    b.instance("i-1", [("eni-1", "subnet-a", "10.0.1.10", ["sg-1"])], public_ip="198.51.100.7")
    snap = run(b, "P-T37")
    (p,) = paths(snap, planner="ec2_inbound")
    assert results(p, "nacl_return") == [(443, 443, "unknown")]
    assert "32768-60999" in " ".join(hop(p, "nacl_return").missing_data)
    assert p.verdict.value == "indeterminate"


def test_t38_protocols_all_icmp_and_esp() -> None:
    b = public_world()
    b.rt("rtb-a", [route("0.0.0.0/0", GatewayId="igw-1")], ["subnet-a"], main=True)
    b.sg(
        "sg-1",
        [
            ingress("-1", None, None, "0.0.0.0/0"),
            ingress("icmp", -1, -1, "0.0.0.0/0"),
            ingress("50", None, None, "0.0.0.0/0"),
        ],
    )
    b.instance("i-1", [("eni-1", "subnet-a", "10.0.1.10", ["sg-1"])], public_ip="198.51.100.7")
    snap, notes = analyze(b.scan())
    assert_golden("P-T38", snap)
    got = sorted(
        (p.protocol.value, p.segments[0].port_range[0], p.segments[-1].port_range[1])
        for p in paths(snap, planner="ec2_inbound", family="ipv4")
    )
    assert got == [("tcp", 0, 65535), ("udp", 0, 65535)]
    assert [n.reason for n in notes] == ["unsupported_protocol"]
    assert "protocol 50" in notes[0].detail


# ----------------------------------------------------------------------------- LB


def alb_world(
    azs: str = "acd",
    lb_type: str = "application",
    ip_type: str = "ipv4",
    ipv6: bool = False,
    sg: bool = True,
) -> tuple[B, str]:
    b = B().vpc(ipv6="2600:1f18::/56" if ipv6 else None).igw()
    subnets = []
    for i, az in enumerate(azs):
        sid = f"subnet-{az}"
        b.subnet(
            sid, az=az, cidr=f"10.0.{i + 1}.0/24", ipv6=f"2600:1f18:0:{i}::/64" if ipv6 else None
        )
        subnets.append(sid)
    b.subnet("subnet-app", az=azs[0], cidr="10.0.100.0/24")
    b.rt(
        "rtb-pub",
        [route("0.0.0.0/0", GatewayId="igw-1"), route("::/0", GatewayId="igw-1")],
        subnets,
        main=True,
    )
    b.rt("rtb-app", [], ["subnet-app"])
    b.nacl("acl-1", subnets + ["subnet-app"], ALLOW_ALL_V6, default=True)
    b.sg(
        "sg-lb",
        [ingress("tcp", 443, 443, "0.0.0.0/0", "::/0"), ingress("tcp", 80, 80, "0.0.0.0/0")],
    )
    b.sg("sg-app", [ingress("tcp", 8080, 8080, "sg-lb"), ingress("udp", 53, 53, "10.0.1.0/24")])
    b.instance("i-app", [("eni-app", "subnet-app", "10.0.100.10", ["sg-app"])])
    lb = b.lb("front", subnets, ["sg-lb"] if sg else [], lb_type=lb_type, ip_type=ip_type)
    return b, lb


def test_t28_alb_one_az_blocked_by_nacl() -> None:
    b, lb = alb_world("acd")
    b.w.data[("ec2", R, "DescribeNetworkAcls")] = []
    b.nacl("acl-1", ["subnet-a", "subnet-c", "subnet-app"], ALLOW_ALL_V6, default=True)
    b.nacl("acl-d", ["subnet-d"], [nacl_entry(50, "deny", proto="6", ports=(443, 443))] + ALLOW_ALL)
    tg = b.tg("app", port=8080, targets=[{"Id": "i-app", "Port": 8080}])
    b.listener(lb, 443, "HTTPS", tg)
    snap = run(b, "P-T28")
    front = {p.via.az: p.verdict.value for p in paths(snap, planner="lb_inbound", dest=lb)}
    assert front == {
        f"{R}a": "reachable_by_config",
        f"{R}c": "reachable_by_config",
        f"{R}d": "blocked",
    }
    backend = paths(snap, planner="lb_inbound", dest=INSTANCE("i-app"))
    assert len(backend) == 3
    assert {p.verdict.value for p in backend if p.via.az != f"{R}d"} == {"reachable_by_config"}


def test_t29_dualstack_without_public_ipv4() -> None:
    b, lb = alb_world("ac", ip_type="dualstack-without-public-ipv4", ipv6=True)
    tg = b.tg("app", port=8080, targets=[{"Id": "i-app", "Port": 8080}])
    b.listener(lb, 443, "HTTPS", tg)
    snap = run(b, "P-T29")
    v4 = paths(snap, planner="lb_inbound", dest=lb, family="ipv4")
    assert v4 and all(results(p, "lb_public_node") == [(443, 443, "fail")] for p in v4)
    v6 = paths(snap, planner="lb_inbound", dest=lb, family="ipv6")
    assert v6 and all(p.verdict.value == "reachable_by_config" for p in v6)


def test_t30_listener_rules() -> None:
    b, lb = alb_world("a")
    open_tg = b.tg("open", port=8080, targets=[{"Id": "i-app", "Port": 8080}])
    idle_tg = b.tg("idle", port=8080, targets=[{"Id": "i-app", "Port": 8080}])
    b.listener(
        lb,
        443,
        "HTTPS",
        open_tg,
        rules=[
            {
                "RuleArn": "rule/office",
                "Priority": "10",
                "Conditions": [{"Field": "source-ip", "Values": ["203.0.113.0/24"]}],
                "Actions": [{"Type": "forward", "Order": 1, "TargetGroupArn": open_tg}],
            },
            {
                "RuleArn": "rule/sso",
                "Priority": "20",
                "Conditions": [{"Field": "path-pattern", "Values": ["/admin/*"]}],
                "Actions": [
                    {
                        "Type": "authenticate-oidc",
                        "Order": 1,
                        "AuthenticateOidcConfig": {"OnUnauthenticatedRequest": "authenticate"},
                    },
                    {"Type": "forward", "Order": 2, "TargetGroupArn": open_tg},
                ],
            },
            {
                "RuleArn": "rule/canary",
                "Priority": "30",
                "Conditions": [{"Field": "path-pattern", "Values": ["/beta/*"]}],
                "Actions": [
                    {
                        "Type": "forward",
                        "Order": 1,
                        "ForwardConfig": {
                            "TargetGroups": [
                                {"TargetGroupArn": open_tg, "Weight": 1},
                                {"TargetGroupArn": idle_tg, "Weight": 0},
                            ]
                        },
                    }
                ],
            },
        ],
    )
    b.listener(lb, 80, "HTTP", None)  # fixed-response / redirect only
    snap = run(b, "P-T30")
    by_rule = {}
    for p in paths(snap, planner="lb_inbound", dest=INSTANCE("i-app")):
        by_rule.setdefault((p.via.rule_priority, p.via.target_group), p)
    office = by_rule[(10, open_tg)]
    assert results(office, "listener_rule_condition") == [(443, 443, "fail")]
    assert office.attributes.restricted_sources == ["203.0.113.0/24"]
    assert by_rule[(20, open_tg)].attributes.requires_authentication is True
    assert by_rule[(20, open_tg)].via.conditions_summary == "path-pattern=/admin/*"
    assert results(by_rule[(30, idle_tg)], "weighted_forward") == [(443, 443, "fail")]
    assert results(by_rule[(30, open_tg)], "weighted_forward") == [(443, 443, "pass")]
    (redirect_front,) = paths(snap, planner="lb_inbound", dest=lb, port=80)
    assert redirect_front.attributes.terminates_at_listener is True
    (https_front,) = paths(snap, planner="lb_inbound", dest=lb, port=443)
    assert https_front.attributes.terminates_at_listener is False
    assert not [
        p
        for p in snap.paths
        if p.planner == "lb_inbound"
        and p.segments[0].port_range[0] == 80
        and p.destination.node != lb
    ]


def test_t11_nlb_without_security_groups() -> None:
    b, lb = alb_world("a", lb_type="network", sg=False)
    b.sg("sg-open", [ingress("tcp", 8080, 8080, "0.0.0.0/0")])
    b.instance("i-open", [("eni-open", "subnet-app", "10.0.100.20", ["sg-open"])])
    tg = b.tg("open", port=8080, targets=[{"Id": "i-open", "Port": 8080}], protocol="TCP")
    b.listener(lb, 443, "TCP", tg)
    snap = run(b, "P-T11")
    (front,) = paths(snap, planner="lb_inbound", dest=lb)
    assert results(front, "security_group") == [(443, 443, "not_applicable")]
    (back,) = paths(snap, planner="lb_inbound", dest=INSTANCE("i-open"))
    assert results(back, "target_security_group") == [(443, 443, "pass")]
    assert any("cross-zone" in m for m in hop(back, "target_nacl_inbound").missing_data)


def test_t31_nlb_udp_target_sg_allows_only_lb_subnets() -> None:
    b, lb = alb_world("a", lb_type="network", sg=False)
    tg = b.tg("dns", port=53, targets=[{"Id": "i-app", "Port": 53}], protocol="UDP")
    b.listener(lb, 53, "UDP", tg)
    snap = run(b, "P-T31")
    (front,) = paths(snap, planner="lb_inbound", dest=lb)
    assert front.protocol.value == "udp"
    assert results(front, "security_group") == [(53, 53, "not_applicable")]
    (back,) = paths(snap, planner="lb_inbound", dest=INSTANCE("i-app"))
    assert results(back, "target_security_group") == [(53, 53, "unknown")]
    assert any(
        "client IP preservation" in m for m in hop(back, "target_security_group").missing_data
    )
    assert back.verdict.value == "indeterminate"


# ----------------------------------------------------------------------------- RDS


def rds_world() -> B:
    b = B().vpc().igw()
    b.subnet("subnet-pub", az="a", cidr="10.0.1.0/24").subnet(
        "subnet-priv", az="a", cidr="10.0.2.0/24"
    )
    b.subnet("subnet-priv2", az="a", cidr="10.0.3.0/24").subnet(
        "subnet-c", az="c", cidr="10.0.4.0/24"
    )
    b.rt("rtb-pub", [route("0.0.0.0/0", GatewayId="igw-1")], ["subnet-pub", "subnet-c"])
    b.rt("rtb-main", [], main=True)
    b.nacl("acl-1", ["subnet-pub", "subnet-priv", "subnet-priv2", "subnet-c"], default=True)
    b.sg("sg-db", [ingress("tcp", 5432, 5432, "0.0.0.0/0")])
    return b


def test_t32_public_rds_single_candidate() -> None:
    b = rds_world()
    db = b.rds("db", "a", ["subnet-pub", "subnet-c"], ["sg-db"], public=True)
    snap = run(b, "P-T32")
    (p,) = paths(snap, planner="rds_inbound")
    assert p.verdict.value == "reachable_by_config"
    assert hop(p, "rds_public_endpoint").evidence[0].rule_id == "DERIVE-RDS-PUBLIC-ENDPOINT"
    rules = [e.rule_id for e in hop(p, "route_to_internet").evidence]
    assert "DERIVE-RDS-SINGLE-SUBNET-AZ" in rules
    assert p.destination.node == db


def test_t33_rds_candidates_disagree() -> None:
    b = rds_world()
    b.rds("db", "a", ["subnet-pub", "subnet-priv"], ["sg-db"], public=True)
    snap = run(b, "P-T33")
    (p,) = paths(snap, planner="rds_inbound")
    h = hop(p, "route_to_internet")
    assert [s.result.value for s in h.segments] == ["unknown"]
    assert sorted(c.result.value for c in h.candidates) == ["fail", "pass"]
    assert p.verdict.value == "indeterminate"


def test_t34_rds_candidates_both_private() -> None:
    b = rds_world()
    b.rds("db", "a", ["subnet-priv", "subnet-priv2"], ["sg-db"], public=True)
    snap = run(b, "P-T34")
    (p,) = paths(snap, planner="rds_inbound")
    h = hop(p, "route_to_internet")
    assert [s.result.value for s in h.segments] == ["fail"]
    assert h.evidence[0].rule_id == "DERIVE-ALL-CANDIDATES"
    assert p.verdict.value == "blocked"


def test_rds_private_endpoint_ends_the_path() -> None:
    b = rds_world()
    b.rds("db", "a", ["subnet-pub", "subnet-c"], ["sg-db"], public=False)
    snap, _ = analyze(b.scan())
    (p,) = paths(snap, planner="rds_inbound")
    assert [h.hop for h in p.hops] == ["rds_public_endpoint"]
    assert p.verdict.value == "blocked"


def test_rds_failover_verdict() -> None:
    b = rds_world()
    b.rds(
        "db", "a", ["subnet-priv", "subnet-c"], ["sg-db"], public=True, multi_az=True, secondary="c"
    )
    snap, _ = analyze(b.scan())
    (p,) = paths(snap, planner="rds_inbound")
    assert p.verdict.value == "blocked"
    assert p.attributes.failover_verdict.value == "reachable_by_config"


# ----------------------------------------------------------------------------- engine


def test_paths_are_byte_identical_across_runs() -> None:
    b, lb = alb_world("acd")
    tg = b.tg("app", port=8080, targets=[{"Id": "i-app", "Port": 8080}])
    b.listener(lb, 443, "HTTPS", tg)
    snap = b.scan()
    first = json.dumps([p.model_dump(mode="json") for p in analyze(snap)[0].paths])
    second = json.dumps([p.model_dump(mode="json") for p in analyze(snap)[0].paths])
    assert first == second


def test_max_paths_keeps_frontends_and_one_target_per_group() -> None:
    b, lb = alb_world("acd")
    for i in range(4):
        b.instance(f"i-{i}", [(f"eni-{i}", "subnet-app", f"10.0.100.{30 + i}", ["sg-app"])])
    tg = b.tg("app", port=8080, targets=[{"Id": f"i-{i}", "Port": 8080} for i in range(4)])
    b.listener(lb, 443, "HTTPS", tg)
    snap, notes = analyze(b.scan(), max_paths=5)
    front = [p for p in snap.paths if p.destination.node == lb]
    back = [p for p in snap.paths if p.planner == "lb_inbound" and p.destination.node != lb]
    assert len(front) == 3 and len(back) == 3  # one target per (AZ, listener, rule, TG)
    assert any(n.reason == "path_limit" for n in notes)
