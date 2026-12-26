"""Network rules NET-001..NET-007 (SPEC §7.9). Severity defaults are §13-13 (a human decision)."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable

from infraviz.analyze.context import AnalysisContext, is_any
from infraviz.analyze.rules.base import Draft, RuleSpec
from infraviz.analyze.rules.paths_common import Ranges, path_drafts
from infraviz.schema.enums import Category as C
from infraviz.schema.enums import DecisionBasis, Family, NodeType, PathVerdict, Severity
from infraviz.schema.enums import ExposureType as X
from infraviz.schema.enums import RelationshipKind as K
from infraviz.schema.models import Path, SecurityGroupNode, SgRule

ADMIN_PORTS = (22, 3389)
DB_PORTS = (3306, 5432, 1433, 1521, 6379, 27017)
SENSITIVE = ADMIN_PORTS + DB_PORTS
EC2_OPS = (
    ("ec2", "DescribeNetworkInterfaces"),
    ("ec2", "DescribeSecurityGroups"),
    ("ec2", "DescribeRouteTables"),
    ("ec2", "DescribeNetworkAcls"),
    ("ec2", "DescribeSubnets"),
)
EXPOSURE = (
    (C.CONFIGURATION_EXPOSURE, X.NETWORK_REACHABILITY),
    (C.POTENTIAL_EXPOSURE, X.NETWORK_REACHABILITY),
    (C.CONFIGURATION_RISK, X.NETWORK_REACHABILITY),
)


def _constant(severity: Severity) -> Callable[[Ranges], Severity]:
    return lambda _rs: severity


def _touches(rs: Ranges, ports: tuple[int, ...]) -> bool:
    return any(lo <= p <= hi for lo, hi in rs for p in ports)


def _paths(ctx: AnalysisContext, planner: str) -> list[Path]:
    return sorted((p for p in ctx.snap.paths if p.planner == planner), key=lambda p: p.id)


class Net001:
    spec = RuleSpec(
        "NET-001",
        1,
        "EC2 network interface reachable from the internet",
        EC2_OPS + (("ec2", "DescribeInstances"),),
        (NodeType.EC2_INSTANCE,),
        ("ec2_inbound",),
        EXPOSURE,
        ("V-018", "V-019"),
    )

    def evaluate(self, ctx: AnalysisContext) -> list[Draft]:
        out = []
        for p in _paths(ctx, "ec2_inbound"):
            eni = p.hops[0].node if p.hops else None
            resources = [p.destination.node or ""] + ([eni] if eni else [])
            out += path_drafts(
                ctx,
                p,
                resources,
                lambda rs: Severity.HIGH if _touches(rs, SENSITIVE) else Severity.MEDIUM,
                f"Instance {ctx.nodes[p.destination.node or ''].name}",
            )
        return out


class Net002:
    spec = RuleSpec(
        "NET-002",
        1,
        "Load balancer reachable from the internet",
        EC2_OPS
        + (
            ("elbv2", "DescribeLoadBalancers"),
            ("elbv2", "DescribeListeners"),
            ("elbv2", "DescribeRules"),
            ("elbv2", "DescribeTargetGroups"),
            ("elbv2", "DescribeTargetHealth"),
        ),
        (NodeType.LOAD_BALANCER,),
        ("lb_inbound",),
        EXPOSURE,
        ("V-010", "V-018", "V-019"),
    )

    def evaluate(self, ctx: AnalysisContext) -> list[Draft]:
        return [d for d in self.drafts(ctx) if d.category != C.CONFIGURATION_RISK]

    def drafts(self, ctx: AnalysisContext) -> list[Draft]:
        """Exposure drafts and the AZ-mismatch risk; NET-006 takes the latter."""
        groups: dict[tuple[str, str, str], dict[str, list[Path]]] = defaultdict(
            lambda: {"front": [], "back": []}
        )
        for p in _paths(ctx, "lb_inbound"):
            lb = p.hops[0].node or ""
            key = (lb, p.via.listener or "", p.source.family.value if p.source.family else "")
            groups[key]["front" if p.destination.node == lb else "back"].append(p)
        out = []
        for (lb, _listener, _family), g in sorted(groups.items()):
            name = ctx.nodes[lb].name if lb in ctx.nodes else lb
            reached = [
                p
                for p in g["back"]
                if p.verdict in (PathVerdict.REACHABLE_BY_CONFIG, PathVerdict.PARTIALLY_REACHABLE)
            ]
            authenticated = bool(reached) and all(
                p.attributes.requires_authentication for p in reached
            )
            severity = Severity.LOW if reached and not authenticated else Severity.INFO
            front = g["front"]
            # One finding per listener x family; the per-AZ paths hang under it (SPEC §13-18).
            representative = next((p for p in front if p.verdict != PathVerdict.BLOCKED), None)
            if representative is not None:
                drafts = path_drafts(
                    ctx,
                    representative,
                    [lb] + sorted({p.destination.node or "" for p in reached}),
                    _constant(severity),
                    f"Load balancer {name}",
                )
                for d in drafts:
                    if d.category == C.POTENTIAL_EXPOSURE:
                        d.severity = Severity.INFO
                    if authenticated:
                        d.description = "Every rule that reaches a target requires authentication."
                out += drafts
            verdicts = {p.via.az: p.verdict for p in front}
            if len(set(verdicts.values())) > 1:
                out.append(
                    Draft(
                        C.CONFIGURATION_RISK,
                        X.NETWORK_REACHABILITY,
                        Severity.LOW,
                        [lb],
                        f"Load balancer {name} is reachable from the internet in some availability "
                        "zones but not others",
                        DecisionBasis.HOP_FAILED,
                        ctx.nodes[lb].region if lb in ctx.nodes else None,
                        path=next(p for p in front if p.verdict == PathVerdict.BLOCKED),
                        description="; ".join(
                            f"{az}: {v.value}"
                            for az, v in sorted(verdicts.items(), key=lambda kv: kv[0] or "")
                        ),
                    )
                )
        return out


class Net006:
    """Kept as its own rule id for the AZ mismatch (SPEC §7.9); NET-002 builds it."""

    spec = RuleSpec(
        "NET-006",
        1,
        "Availability zones disagree for a load balancer",
        Net002.spec.requires_operations,
        (NodeType.LOAD_BALANCER,),
        ("lb_inbound",),
        ((C.CONFIGURATION_RISK, X.NETWORK_REACHABILITY),),
        ("V-010",),
    )

    def evaluate(self, ctx: AnalysisContext) -> list[Draft]:
        return [d for d in Net002().drafts(ctx) if d.category == C.CONFIGURATION_RISK]


class Net003:
    spec = RuleSpec(
        "NET-003",
        1,
        "RDS instance reachable from the internet",
        EC2_OPS + (("rds", "DescribeDBInstances"),),
        (NodeType.RDS_INSTANCE,),
        ("rds_inbound",),
        EXPOSURE,
        ("V-014", "V-018", "V-019"),
    )

    def evaluate(self, ctx: AnalysisContext) -> list[Draft]:
        out = []
        for p in _paths(ctx, "rds_inbound"):
            rds = p.destination.node or ""
            out += path_drafts(
                ctx, p, [rds], lambda _rs: Severity.HIGH, f"Database {ctx.nodes[rds].name}"
            )
        return out


class Net007:
    spec = RuleSpec(
        "NET-007",
        1,
        "RDS exposure changes on failover",
        Net003.spec.requires_operations,
        (NodeType.RDS_INSTANCE,),
        ("rds_inbound",),
        ((C.CONFIGURATION_RISK, X.NETWORK_REACHABILITY),),
        ("V-014",),
    )

    def evaluate(self, ctx: AnalysisContext) -> list[Draft]:
        out = []
        for p in _paths(ctx, "rds_inbound"):
            fo = p.attributes.failover_verdict
            if fo is None or fo == p.verdict:
                continue
            rds = p.destination.node or ""
            out.append(
                Draft(
                    C.CONFIGURATION_RISK,
                    X.NETWORK_REACHABILITY,
                    Severity.LOW,
                    [rds],
                    f"Database {ctx.nodes[rds].name} changes internet exposure after a failover",
                    DecisionBasis.HOP_FAILED,
                    ctx.nodes[rds].region,
                    path=p,
                    description=f"primary AZ: {p.verdict.value}; standby AZ: {fo.value}",
                )
            )
        return out


def _internet_rules(ctx: AnalysisContext, sg_id: str) -> list[SgRule]:
    sg = ctx.nodes[sg_id]
    if not isinstance(sg, SecurityGroupNode):
        return []
    return [
        r
        for r in sg.properties.ingress
        if any(is_any(s.value, f) for s in r.sources for f in Family)
    ]


def _open_ports(ctx: AnalysisContext, sg_id: str, ports: tuple[int, ...]) -> list[int]:
    found: set[int] = set()
    for rule in _internet_rules(ctx, sg_id):
        if rule.protocol.lower() in ("-1", "6", "tcp"):
            lo = 0 if rule.from_port is None or rule.from_port < 0 else rule.from_port
            hi = 65535 if rule.to_port is None or rule.to_port < 0 else rule.to_port
            found |= {p for p in ports if lo <= p <= hi}
    return sorted(found)


def _icmp_open(ctx: AnalysisContext, sg_id: str) -> bool:
    return any(
        r.protocol.lower() in ("1", "icmp", "58", "icmpv6") for r in _internet_rules(ctx, sg_id)
    )


class Net004:
    spec = RuleSpec(
        "NET-004",
        1,
        "Admin or database port open to the internet in a security group",
        (("ec2", "DescribeSecurityGroups"), ("ec2", "DescribeNetworkInterfaces")),
        (NodeType.SECURITY_GROUP,),
        (),
        ((C.CONFIGURATION_RISK, X.NONE),),
        (),
    )

    def evaluate(self, ctx: AnalysisContext) -> list[Draft]:
        out = []
        for sg in sorted(
            (n for n in ctx.nodes.values() if n.type == NodeType.SECURITY_GROUP), key=lambda n: n.id
        ):
            ports = _open_ports(ctx, sg.id, SENSITIVE)
            if not ports:
                continue
            holders = [
                ctx.nodes[r.source]
                for r in ctx.sources(sg.id, K.USES_SECURITY_GROUP)
                if r.source in ctx.nodes
            ]
            public = any(
                h.type == NodeType.ENI and (h.properties.public_ipv4 or h.properties.ipv6_addresses)
                for h in holders
            )
            severity = Severity.HIGH if public else Severity.MEDIUM if holders else Severity.INFO
            out.append(
                Draft(
                    C.CONFIGURATION_RISK,
                    X.NONE,
                    severity,
                    [sg.id] + sorted(h.id for h in holders),
                    f"Security group {sg.name} allows ports {', '.join(map(str, ports))} "
                    "from anywhere",
                    DecisionBasis.SINGLE_SETTING,
                    sg.region,
                    evidence=[
                        {
                            "type": "api_field",
                            "operation": "ec2:DescribeSecurityGroups",
                            "field_path": "SecurityGroups[].IpPermissions[]",
                            "region": sg.region,
                            "collected_at": None,
                            "rule_id": None,
                            "premises": [],
                        }
                    ],
                    description=(
                        "Attached to a network interface with a public address."
                        if public
                        else "Attached to resources without a public address."
                        if holders
                        else "Not attached to anything."
                    ),
                )
            )
        return out


class Net005:
    spec = RuleSpec(
        "NET-005",
        1,
        "ICMP open to the internet in a security group",
        (("ec2", "DescribeSecurityGroups"),),
        (NodeType.SECURITY_GROUP,),
        (),
        ((C.CONFIGURATION_RISK, X.NONE),),
        (),
    )

    def evaluate(self, ctx: AnalysisContext) -> list[Draft]:
        out = []
        for sg in sorted(
            (n for n in ctx.nodes.values() if n.type == NodeType.SECURITY_GROUP), key=lambda n: n.id
        ):
            if _icmp_open(ctx, sg.id):
                out.append(
                    Draft(
                        C.CONFIGURATION_RISK,
                        X.NONE,
                        Severity.INFO,
                        [sg.id],
                        f"Security group {sg.name} allows ICMP from anywhere",
                        DecisionBasis.SINGLE_SETTING,
                        sg.region,
                    )
                )
        return out
