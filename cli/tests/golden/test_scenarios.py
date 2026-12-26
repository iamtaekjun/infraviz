"""SPEC §10.2 mock-integration scenarios for Phase 1a (T01-T27, T39-T41).

Each test asserts the scenario's verification points explicitly and pins the whole output with a
golden file (INFRAVIZ_UPDATE_GOLDEN=1 rewrites). Analysis expectations are Phase 2a.
"""

from __future__ import annotations

from typing import Any

import pytest

from infraviz.collectors.s3 import normalize_location
from infraviz.scan import exit_code, failure_hints, summarize_status
from infraviz.schema.enums import CollectionStatus as CS
from infraviz.schema.integrity import check_integrity
from infraviz.schema.models import Node, Snapshot
from worlds import ACCOUNT, B, R, assert_golden, ingress, nacl_entry, route


def ec2(kind: str, short: str) -> str:
    return f"arn:aws:ec2:{R}:{ACCOUNT}:{kind}/{short}"


SUBNET = lambda s: ec2("subnet", s)  # noqa: E731
ENI = lambda s: ec2("network-interface", s)  # noqa: E731
SG = lambda s: ec2("security-group", s)  # noqa: E731
RTB = lambda s: ec2("route-table", s)  # noqa: E731


def run(b: B, name: str, **opts: Any) -> Snapshot:
    snap = b.scan(**opts)
    report = check_integrity(snap)
    assert report.errors == [], report.errors
    for rel in snap.relationships:
        assert rel.evidence, rel.id
        if rel.certainty.value == "derived":
            assert all(e.rule_id and e.premises for e in rel.evidence), rel.id
    assert_golden(name, snap)
    return snap


def node(snap: Snapshot, node_id: str) -> Node:
    return next(n for n in snap.nodes if n.id == node_id)


def rels(snap: Snapshot, kind: str, source: str | None = None) -> list[Any]:
    return [
        r
        for r in snap.relationships
        if r.kind.value == kind and (source is None or r.source == source)
    ]


def op(snap: Snapshot, service: str, operation: str, region: str | None = R) -> Any:
    return next(
        o
        for o in snap.collection.operations
        if (o.service, o.operation, o.region) == (service, operation, region)
    )


def summary(snap: Snapshot, service: str, region: str | None = R) -> CS:
    return next(
        s.status for s in snap.collection.summary if (s.service, s.region) == (service, region)
    )


def base(ipv6: bool = False) -> B:
    b = B().vpc(ipv6="2001:db8::/56" if ipv6 else None)
    b.subnet("subnet-a", cidr="10.0.1.0/24", ipv6="2001:db8::/64" if ipv6 else None)
    b.subnet("subnet-c", az="c", cidr="10.0.2.0/24")
    b.nacl("acl-1", ["subnet-a", "subnet-c"], default=True)
    return b


def test_t01_multi_eni_secondary_subnet() -> None:
    b = base().rt("rtb-main", [], main=True)
    b.sg("sg-a").sg("sg-b")
    b.instance(
        "i-1",
        [
            ("eni-1", "subnet-a", "10.0.1.10", ["sg-a"]),
            ("eni-2", "subnet-c", "10.0.2.10", ["sg-b"]),
        ],
    )
    snap = run(b, "T01")
    inst = node(snap, ec2("instance", "i-1"))
    assert inst.containment.parent == SUBNET("subnet-a")
    assert inst.containment.certainty.value == "confirmed"
    assert [r.target for r in rels(snap, "uses_security_group", ENI("eni-1"))] == [SG("sg-a")]
    assert [r.target for r in rels(snap, "uses_security_group", ENI("eni-2"))] == [SG("sg-b")]
    assert [r.target for r in rels(snap, "eni_in_subnet", ENI("eni-2"))] == [SUBNET("subnet-c")]
    assert [r.target for r in rels(snap, "eni_attached_to", ENI("eni-2"))] == [inst.id]
    assert rels(snap, "eni_attached_to", ENI("eni-2"))[0].properties["device_index"] == 1


def test_t02_dualstack_nat_v4_igw_v6() -> None:
    b = base(ipv6=True).igw().nat("nat-1", "subnet-c")
    b.rt(
        "rtb-a",
        [route("0.0.0.0/0", NatGatewayId="nat-1"), route("::/0", GatewayId="igw-1")],
        ["subnet-a"],
    )
    b.rt("rtb-main", [], main=True)
    snap = run(b, "T02")
    rs = node(snap, SUBNET("subnet-a")).properties.routing_summary
    assert rs.classification.ipv4.value == "nat_egress"
    assert rs.classification.ipv6.value == "public_route"


def test_t03_dualstack_eigw() -> None:
    b = base(ipv6=True).eigw()
    b.rt("rtb-a", [route("::/0", EgressOnlyInternetGatewayId="eigw-1")], ["subnet-a"])
    b.rt("rtb-main", [], main=True)
    snap = run(b, "T03")
    rs = node(snap, SUBNET("subnet-a")).properties.routing_summary
    assert rs.classification.ipv6.value == "egress_only"
    assert rs.ipv6_default.target_type.value == "egress_only_internet_gateway"


def test_t04_ipv6_only_subnet() -> None:
    b = B().vpc(ipv6="2001:db8::/56").igw()
    b.subnet("subnet-6", cidr=None, ipv6="2001:db8::/64", ipv6_native=True)
    b.rt("rtb-main", [route("::/0", GatewayId="igw-1")], main=True)
    snap = run(b, "T04")
    props = node(snap, SUBNET("subnet-6")).properties
    assert props.cidr_ipv4 is None and props.ipv6_native
    assert props.routing_summary.classification.ipv4.value == "private"
    assert props.routing_summary.classification.ipv6.value == "public_route"


def test_t05_main_route_table_is_derived() -> None:
    b = base().rt("rtb-main", [], main=True).rt("rtb-x", [], ["subnet-c"])
    snap = run(b, "T05")
    (main,) = rels(snap, "subnet_route_table", SUBNET("subnet-a"))
    assert main.target == RTB("rtb-main") and main.certainty.value == "derived"
    assert main.evidence[0].rule_id == "DERIVE-MAIN-RT"
    (explicit,) = rels(snap, "subnet_route_table", SUBNET("subnet-c"))
    assert explicit.target == RTB("rtb-x") and explicit.certainty.value == "confirmed"


def test_t06_blackhole_route() -> None:
    b = base().igw()
    b.rt("rtb-main", [route("0.0.0.0/0", GatewayId="igw-1", State="blackhole")], main=True)
    snap = run(b, "T06")
    (r,) = rels(snap, "route", RTB("rtb-main"))
    assert r.properties["state"] == "blackhole"
    rs = node(snap, SUBNET("subnet-a")).properties.routing_summary
    assert rs.classification.ipv4.value == "blackhole"


def test_t07_appliance_specific_route() -> None:
    b = base().igw().sg("sg-fw")
    b.instance("i-fw", [("eni-fw", "subnet-c", "10.0.2.5", ["sg-fw"])])
    b.rt(
        "rtb-main",
        [route("0.0.0.0/0", GatewayId="igw-1"), route("10.9.0.0/16", NetworkInterfaceId="eni-fw")],
        main=True,
    )
    snap = run(b, "T07")
    assert node(
        snap, SUBNET("subnet-a")
    ).properties.routing_summary.has_more_specific_routes_to_appliances


def test_t08_alb_three_azs() -> None:
    b = base().subnet("subnet-d", az="d", cidr="10.0.3.0/24").rt("rtb-main", [], main=True)
    b.sg("sg-alb")
    lb = b.lb("alb", ["subnet-a", "subnet-c", "subnet-d"], ["sg-alb"])
    snap = run(b, "T08")
    assert node(snap, lb).containment.parent == ec2("vpc", "vpc-1")
    assert len(rels(snap, "lb_in_subnet", lb)) == 3


def test_t09_ip_target_group() -> None:
    b = base().rt("rtb-main", [], main=True)
    b.eni("eni-t", "subnet-a", "10.0.1.20")
    b.eni("eni-d1", "subnet-a", "10.0.1.30")
    b.eni("eni-d2", "subnet-c", "10.0.1.30")  # same IP: ambiguous on purpose
    tg = b.tg(
        "ip-tg",
        "ip",
        targets=[
            {"Id": "10.0.1.20", "Port": 80, "AvailabilityZone": f"{R}a"},
            {"Id": "192.0.2.9", "Port": 80, "AvailabilityZone": "all"},
            {"Id": "10.0.1.30", "Port": 80, "AvailabilityZone": f"{R}a"},
        ],
    )
    snap = run(b, "T09")
    targets = {r.target: r for r in rels(snap, "targets", tg)}
    assert targets[ENI("eni-t")].certainty.value == "derived"
    assert targets[ENI("eni-t")].evidence[0].rule_id == "DERIVE-IP-TARGET-ENI"
    ext = targets["external:vpc-1:ip:192.0.2.9"]
    assert ext.certainty.value == "confirmed"
    (u,) = [u for u in snap.unresolved if u.subject == tg]
    assert u.reason.value == "ambiguous" and u.candidates == [ENI("eni-d1"), ENI("eni-d2")]


def test_t10_lambda_and_alb_target_groups() -> None:
    b = base().rt("rtb-main", [], main=True)
    fn = b.lambda_fn("handler")
    alb = b.lb("inner", ["subnet-a", "subnet-c"])
    tg_l = b.tg("lambda-tg", "lambda", targets=[{"Id": fn}], vpc=None)
    tg_a = b.tg("alb-tg", "alb", port=80, targets=[{"Id": alb, "Port": 80}], protocol="TCP")
    snap = run(b, "T10")
    assert node(snap, tg_l).containment.parent == f"synthetic:region:{R}"
    assert [(r.target, r.certainty.value) for r in rels(snap, "targets", tg_l)] == [
        (fn, "confirmed")
    ]
    assert [(r.target, r.certainty.value) for r in rels(snap, "targets", tg_a)] == [
        (alb, "confirmed")
    ]


def test_t11_nlb_without_security_groups() -> None:
    b = base().rt("rtb-main", [], main=True)
    nlb = b.lb("nlb", ["subnet-a"], lb_type="network")
    snap = run(b, "T11")
    assert node(snap, nlb).properties.sg_enforced is False
    assert rels(snap, "uses_security_group", nlb) == []


def test_t12_alb_rules_host_based_and_weighted() -> None:
    b = base().rt("rtb-main", [], main=True)
    api, web, canary = b.tg("api"), b.tg("web"), b.tg("canary")
    alb = b.lb("alb", ["subnet-a", "subnet-c"])
    b.listener(
        alb,
        443,
        "HTTPS",
        web,
        rules=[
            {
                "RuleArn": "rule/api",
                "Priority": "10",
                "Conditions": [
                    {
                        "Field": "host-header",
                        "Values": ["api.example.com"],
                        "HostHeaderConfig": {"Values": ["api.example.com"]},
                    }
                ],
                "Actions": [{"Type": "forward", "Order": 1, "TargetGroupArn": api}],
            },
            {
                "RuleArn": "rule/weighted",
                "Priority": "20",
                "Conditions": [{"Field": "path-pattern", "Values": ["/app/*"]}],
                "Actions": [
                    {
                        "Type": "forward",
                        "Order": 1,
                        "ForwardConfig": {
                            "TargetGroups": [
                                {"TargetGroupArn": web, "Weight": 90},
                                {"TargetGroupArn": canary, "Weight": 10},
                            ]
                        },
                    }
                ],
            },
        ],
    )
    snap = run(b, "T12")
    fwd = rels(snap, "listener_forwards", alb)
    discs = sorted(
        (r.target, r.id[len(f"rel:traffic:listener_forwards:{alb}:{r.target}:") :]) for r in fwd
    )
    assert discs == sorted(
        [(api, "443:10:1"), (web, "443:20:1"), (canary, "443:20:1"), (web, "443:default:1")]
    )
    weights = {(r.target, r.properties["rule_arn"]): r.properties["weight"] for r in fwd}
    assert weights[(web, "rule/weighted")] == 90 and weights[(canary, "rule/weighted")] == 10
    rule = node(snap, alb).properties.listeners[0].rules[0]
    assert rule.priority == 10
    assert rule.conditions[0].model_extra == {"HostHeaderConfig": {"Values": ["api.example.com"]}}


def test_t13_rds_single_subnet_per_az() -> None:
    b = base().rt("rtb-main", [], main=True)
    db = b.rds("db", "a", ["subnet-a", "subnet-c"])
    snap = run(b, "T13")
    c = node(snap, db).containment
    assert c.parent == SUBNET("subnet-a") and c.certainty.value == "derived"
    assert c.evidence[0].rule_id == "DERIVE-RDS-SINGLE-SUBNET-AZ"


def test_t14_rds_two_subnets_same_az() -> None:
    b = base().subnet("subnet-a2", cidr="10.0.4.0/24").rt("rtb-main", [], main=True)
    db = b.rds("db", "a", ["subnet-a", "subnet-a2", "subnet-c"])
    snap = run(b, "T14")
    assert node(snap, db).containment.parent == f"synthetic:az:{R}:{R}a:vpc-1"
    (u,) = [u for u in snap.unresolved if u.subject == db]
    assert u.reason.value == "ambiguous"
    assert u.candidates == sorted([SUBNET("subnet-a"), SUBNET("subnet-a2")])


def test_t15_rds_multi_az() -> None:
    b = base().rt("rtb-main", [], main=True)
    db = b.rds("db", "a", ["subnet-a", "subnet-c"], multi_az=True, secondary="c")
    snap = run(b, "T15")
    assert [n.id for n in snap.nodes if n.type.value == "rds_instance"] == [db]
    assert node(snap, db).properties.secondary_az == f"{R}c"


def test_t16_ecs_awsvpc_and_bridge() -> None:
    b = base().rt("rtb-main", [], main=True).sg("sg-svc")
    b.eni(
        "eni-task",
        "subnet-a",
        "10.0.1.40",
        ["sg-svc"],
        interface_type="interface",
        requester_managed=True,
    )
    tg = b.tg(
        "svc-tg", "ip", targets=[{"Id": "10.0.1.40", "Port": 8080, "AvailabilityZone": f"{R}a"}]
    )
    cluster = b.ecs_cluster("main")
    svc = b.ecs_service(cluster, "api", ["subnet-a"], ["sg-svc"], tg, ["eni-task"])
    legacy = b.ecs_service(cluster, "legacy")
    snap = run(b, "T16")
    assert [r.target for r in rels(snap, "service_registers", svc)] == [tg]
    s = node(snap, svc)
    assert s.containment.parent == ec2("vpc", "vpc-1")
    assert s.containment.evidence[0].rule_id == "DERIVE-ECS-SERVICE-VPC"
    assert s.properties.running_task_eni_ids == ["eni-task"]
    assert node(snap, legacy).containment.parent == f"synthetic:region:{R}"
    (u,) = [u for u in snap.unresolved if u.subject == legacy]
    assert u.reason.value == "not_collected"


def test_t17_vpc_lambdas_share_subnet() -> None:
    b = base().rt("rtb-main", [], main=True).sg("sg-fn")
    b.eni(
        "eni-hyperplane",
        "subnet-a",
        "10.0.1.50",
        ["sg-fn"],
        interface_type="lambda",
        requester_managed=True,
    )
    f1 = b.lambda_fn("one", ["subnet-a"], ["sg-fn"])
    f2 = b.lambda_fn("two", ["subnet-a"], ["sg-fn"])
    snap = run(b, "T17")
    for fn in (f1, f2):
        assert node(snap, fn).containment.parent == ec2("vpc", "vpc-1")
        assert {r.kind.value for r in snap.relationships if r.source == fn} == {
            "configured_in_subnet",
            "uses_security_group",
        }
    assert not [r for r in snap.relationships if r.target in (f1, f2)]


def test_t18_rds_denied_and_partial_target_health() -> None:
    b = base().rt("rtb-main", [], main=True)
    b.rds("db", "a", ["subnet-a"])
    tg1, tg2 = b.tg("one"), b.tg("two")
    b.w.fail("rds", R, "DescribeDBInstances", "AccessDenied")
    b.w.fail("elbv2", R, "DescribeTargetHealth", "AccessDenied", key=tg2)
    snap = run(b, "T18")
    rds_op = op(snap, "rds", "DescribeDBInstances")
    assert rds_op.status == CS.FAILED and rds_op.error_class.value == "permission"
    assert rds_op.required_iam_action == "rds:DescribeDBInstances"
    assert op(snap, "elbv2", "DescribeTargetHealth").status == CS.PARTIAL
    assert summary(snap, "rds") == CS.FAILED and summary(snap, "elbv2") == CS.PARTIAL
    assert exit_code(snap) == 1
    assert any("rds:DescribeDBInstances" in h for h in failure_hints(snap))
    assert tg1 in {n.id for n in snap.nodes}


def test_t19_instances_second_page_fails() -> None:
    b = base().rt("rtb-main", [], main=True)
    b.instance("i-1", [("eni-1", "subnet-a", "10.0.1.10", [])])
    b.instance("i-2", [("eni-2", "subnet-a", "10.0.1.11", [])])
    b.w.page_size = 1
    b.w.fail("ec2", R, "DescribeInstances", "InternalError", 500, page=2)
    snap = run(b, "T19")
    o = op(snap, "ec2", "DescribeInstances")
    assert o.status == CS.PARTIAL and o.pages == 1 and o.error_class.value == "service"
    ids = {n.id for n in snap.nodes}
    assert ec2("instance", "i-1") in ids and ec2("instance", "i-2") not in ids


def test_t21_prefix_list_sources() -> None:
    b = base().rt("rtb-main", [route("pl-s3", GatewayId="vpce-s3")], main=True)
    b.endpoint("vpce-s3", "Gateway", service="com.amazonaws.ap-northeast-2.s3")
    b.sg("sg-1", [ingress("tcp", 443, 443, "pl-aws", "pl-cust", "pl-broken")])
    b.w.put(
        "ec2",
        R,
        "DescribeManagedPrefixLists",
        [
            {
                "PrefixListId": "pl-aws",
                "PrefixListName": "com.amazonaws.global.cloudfront.origin-facing",
                "AddressFamily": "IPv4",
                "OwnerId": "AWS",
            },
            {
                "PrefixListId": "pl-cust",
                "PrefixListName": "office",
                "AddressFamily": "IPv4",
                "OwnerId": ACCOUNT,
            },
            {
                "PrefixListId": "pl-broken",
                "PrefixListName": "x",
                "AddressFamily": "IPv4",
                "OwnerId": ACCOUNT,
            },
            {
                "PrefixListId": "pl-s3",
                "PrefixListName": "com.amazonaws.ap-northeast-2.s3",
                "AddressFamily": "IPv4",
                "OwnerId": "AWS",
            },
        ],
    )
    for pl, cidrs in (
        ("pl-aws", ["130.176.0.0/18"]),
        ("pl-cust", ["198.51.100.0/24"]),
        ("pl-s3", ["52.219.0.0/16"]),
    ):
        b.w.put_keyed("ec2", R, "GetManagedPrefixListEntries", pl, [{"Cidr": c} for c in cidrs])
    b.w.fail("ec2", R, "GetManagedPrefixListEntries", "AccessDenied", key="pl-broken")
    snap = run(b, "T21")
    pls = {p.id: p for p in snap.prefix_lists}
    assert pls["pl-aws"].entries == ["130.176.0.0/18"] and pls["pl-aws"].owner_id == "AWS"
    assert pls["pl-broken"].entries is None
    assert op(snap, "ec2", "GetManagedPrefixListEntries").status == CS.PARTIAL
    sources = node(snap, SG("sg-1")).properties.ingress[0].sources
    assert {s.kind.value for s in sources} == {"prefix_list"}
    assert [r.target for r in rels(snap, "route", RTB("rtb-main"))] == [
        ec2("vpc-endpoint", "vpce-s3")
    ]


def test_t22_sg_references_sg() -> None:
    b = (
        base()
        .rt("rtb-main", [], main=True)
        .sg("sg-lb")
        .sg("sg-app", [ingress("tcp", 8080, 8080, "sg-lb")])
    )
    snap = run(b, "T22")
    (rule,) = node(snap, SG("sg-app")).properties.ingress
    assert [(s.kind.value, s.value) for s in rule.sources] == [("sg", "sg-lb")]


def test_t23_nacl_entries_preserved() -> None:
    entries = [
        nacl_entry(50, "deny", ports=(22, 22), proto="6"),
        nacl_entry(100, "allow", proto="6", ports=(0, 65535)),
        nacl_entry(100, "allow", egress=True, proto="6", ports=(1024, 2048)),
        nacl_entry(32767, "deny"),
        nacl_entry(32767, "deny", egress=True),
    ]
    b = B().vpc().subnet("subnet-a").rt("rtb-main", [], main=True)
    b.nacl("acl-x", ["subnet-a"], entries)
    snap = run(b, "T23")
    got = node(snap, ec2("network-acl", "acl-x")).properties.entries
    assert [(e.rule_number, e.egress, e.action.value, e.port_range) for e in got] == [
        (50, False, "deny", [22, 22]),
        (100, False, "allow", [0, 65535]),
        (100, True, "allow", [1024, 2048]),
        (32767, False, "deny", None),
        (32767, True, "deny", None),
    ]


OFF = {"bpa": False, "ipa": False, "bpp": False, "rpb": False}


def test_t24_s3_policy_and_bpa_data() -> None:
    b = B()
    b.bucket("private-off", pab=OFF, public_policy=False)
    b.bucket("public-off", pab=OFF, public_policy=True)
    b.bucket("acl-public", pab=OFF, acl_public=True)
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
    snap = run(b, "T24")
    acct = node(snap, f"synthetic:account:{ACCOUNT}").properties.bpa_account
    assert acct.restrict_public_buckets is True
    assert node(snap, "arn:aws:s3:::private-off").properties.policy_is_public is False
    assert node(snap, "arn:aws:s3:::public-off").properties.policy_is_public is True
    grants = node(snap, "arn:aws:s3:::acl-public").properties.acl_public_grants
    assert [(g.grantee, g.permission) for g in grants] == [("AllUsers", "READ")]
    assert node(snap, "arn:aws:s3:::private-off").properties.bpa_bucket.block_public_acls is False


def test_t25_s3_not_configured_codes() -> None:
    b = B()
    b.bucket("plain", pab=None, public_policy=None)
    snap = run(b, "T25")
    props = node(snap, "arn:aws:s3:::plain").properties
    assert props.bpa_bucket is None and props.policy_is_public is False
    for name in ("GetPublicAccessBlock", "GetBucketPolicyStatus", "GetBucketTagging"):
        assert op(snap, "s3", name).status == CS.SUCCESS
    assert node(snap, f"synthetic:account:{ACCOUNT}").properties.bpa_account is None
    assert exit_code(snap) == 0


def test_t26_empty_account() -> None:
    snap = run(B(), "T26")
    assert sorted(n.type.value for n in snap.nodes) == ["account", "region"]
    assert snap.relationships == [] and exit_code(snap) == 0


def test_t27_regions_all_with_opt_in_region() -> None:
    b = B()
    b.w.put(
        "ec2",
        R,
        "DescribeRegions",
        [
            {"RegionName": R, "OptInStatus": "opt-in-not-required"},
            {"RegionName": "ap-east-1", "OptInStatus": "not-opted-in"},
        ],
    )
    snap = run(b, "T27", regions=["all"])
    assert snap.metadata.scope.pre_collection.regions == [R]
    o = op(snap, "ec2", "DescribeVpcs", "ap-east-1")
    assert o.status == CS.SKIPPED and o.error_class.value == "region_disabled"
    assert summary(snap, "ec2", "ap-east-1") == CS.SKIPPED
    assert not [c for c in b.w.log if c[1] == "ap-east-1"]


def test_t39_route_target_combinations() -> None:
    b = base().sg("sg-1")
    b.instance("i-nat", [("eni-nat", "subnet-c", "10.0.2.9", ["sg-1"])])
    b.instance("i-legacy", [("eni-legacy", "subnet-c", "10.0.2.8", ["sg-1"])])
    b.igw()
    b.rt(
        "rtb-main",
        [
            route("10.1.0.0/16", NetworkInterfaceId="eni-nat", InstanceId="i-nat"),
            route("10.2.0.0/16", InstanceId="i-legacy"),
            route("10.3.0.0/16", OdbNetworkArn="arn:aws:odb:x"),
            route("10.4.0.0/16", GatewayId="igw-1", State="blackhole"),
            route("10.5.0.0/16", TransitGatewayId="tgw-1"),
            route("10.6.0.0/16", NetworkInterfaceId="eni-other-account"),
        ],
        main=True,
    )
    snap = run(b, "T39")
    by_target = {r.target: r for r in rels(snap, "route", RTB("rtb-main"))}
    assert by_target[ENI("eni-nat")].properties["via_instance_id"] == "i-nat"
    assert ec2("instance", "i-legacy") in by_target
    assert by_target[ec2("internet-gateway", "igw-1")].properties["state"] == "blackhole"
    assert node(snap, "external:vpc-1:tgw-1").properties.target_kind == "transit_gateway"
    assert len(by_target) == 4  # local creates none; unknown / missing create none
    reasons = {
        u.id.rsplit(":", 2)[-1]: u.reason.value
        for u in snap.unresolved
        if u.subject == RTB("rtb-main")
    }
    assert reasons == {"10.3.0.0/16": "unsupported", "10.6.0.0/16": "not_collected"}
    routes = node(snap, RTB("rtb-main")).properties.routes
    assert [r.target_type.value for r in routes][0] == "local"


def test_t40_s3_bucket_region_resolution() -> None:
    b = B()
    b.bucket("listed")  # BucketRegion present
    b.bucket("fallback-local", region=None, location=R)  # GetBucketLocation fallback
    b.bucket("fallback-null", region=None, location=None)  # -> us-east-1 (out of scope)
    b.bucket("fallback-eu", region=None, location="EU")  # -> eu-west-1 (out of scope)
    b.bucket("denied", region=None, location=PermissionError())  # region unknown
    snap = run(b, "T40")
    names = {n.name: n for n in snap.nodes if n.type.value == "s3_bucket"}
    assert set(names) == {"listed", "fallback-local", "denied"}
    assert names["fallback-local"].properties.region == R
    denied = names["denied"]
    assert denied.region is None and denied.containment.parent == f"synthetic:account:{ACCOUNT}"
    (u,) = [u for u in snap.unresolved if u.subject == denied.id]
    assert u.reason.value == "permission_denied"
    assert not [c for c in b.w.log if c[2] == "GetBucketAcl" and c[3].get("Bucket") == "denied"]
    skipped = op(snap, "s3", "GetBucketAcl", "us-east-1")
    assert skipped.status == CS.SKIPPED and "1 bucket" in skipped.detail
    assert op(snap, "s3", "GetBucketAcl", "eu-west-1").status == CS.SKIPPED
    assert op(snap, "s3", "GetBucketAcl", None).status == CS.SKIPPED
    calls = [c for c in b.w.log if c[2] == "GetBucketLocation"]
    assert sorted(c[3]["Bucket"] for c in calls) == [
        "denied",
        "fallback-eu",
        "fallback-local",
        "fallback-null",
    ]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, "us-east-1"),
        ("", "us-east-1"),
        ("EU", "eu-west-1"),
        ("ap-northeast-2", "ap-northeast-2"),
        ("weird", None),
    ],
)
def test_t40_location_constraint_normalization(value: Any, expected: str | None) -> None:
    assert normalize_location(value) == expected


def test_t41_network_vs_permission_errors() -> None:
    b = base().rt("rtb-main", [], main=True)
    b.instance("i-1", [("eni-1", "subnet-a", "10.0.1.10", [])])
    b.instance("i-2", [("eni-2", "subnet-a", "10.0.1.11", [])])
    b.w.page_size = 1
    b.w.fail("ec2", R, "DescribeSecurityGroups", code=None)  # network
    b.w.fail("ec2", R, "DescribeVpcEndpoints", "UnauthorizedOperation")
    b.w.fail("ec2", R, "DescribeInstances", code=None, page=2)  # partial + network
    snap = run(b, "T41")
    sg = op(snap, "ec2", "DescribeSecurityGroups")
    assert (sg.status, sg.error_class.value) == (CS.FAILED, "network")
    assert sg.error_code == "EndpointConnectionError"
    vpce = op(snap, "ec2", "DescribeVpcEndpoints")
    assert (vpce.status, vpce.error_class.value) == (CS.FAILED, "permission")
    inst = op(snap, "ec2", "DescribeInstances")
    assert (inst.status, inst.error_class.value) == (CS.PARTIAL, "network")
    hints = failure_hints(snap)
    assert any("network" in h for h in hints)
    assert any("ec2:DescribeVpcEndpoints" in h for h in hints)
    assert not any("ec2:DescribeSecurityGroups" in h for h in hints)


@pytest.mark.parametrize(
    ("statuses", "expected"),
    [
        ([CS.SKIPPED, CS.SKIPPED], CS.SKIPPED),
        ([CS.NOT_APPLICABLE, CS.SKIPPED], CS.NOT_APPLICABLE),
        ([CS.SUCCESS, CS.NOT_APPLICABLE, CS.SKIPPED], CS.SUCCESS),
        ([CS.SUCCESS, CS.PARTIAL], CS.PARTIAL),
        ([CS.PARTIAL, CS.FAILED, CS.SUCCESS], CS.FAILED),
        ([CS.NOT_APPLICABLE], CS.NOT_APPLICABLE),
    ],
)
def test_t41_summary_priority(statuses: list[CS], expected: CS) -> None:
    assert summarize_status(statuses) == expected
