"""Load balancer hops (SPEC §7.6.2) and the RDS public endpoint hop (§7.6.3)."""

from __future__ import annotations

from infraviz.analyze.context import AnalysisContext, is_any
from infraviz.analyze.hops.base import HopInput, HopOutcome, api, derivation, single, unknown
from infraviz.schema.enums import Family, HopResult, LbIpAddressType, NodeType
from infraviz.schema.enums import RelationshipKind as K

DERIVE_LB_NODE_PER_SUBNET = "DERIVE-LB-NODE-PER-SUBNET"
DERIVE_RDS_PUBLIC_ENDPOINT = "DERIVE-RDS-PUBLIC-ENDPOINT"
DERIVE_ALL_CANDIDATES = "DERIVE-ALL-CANDIDATES"
ANALYZE_DERIVATION_RULES = (
    DERIVE_LB_NODE_PER_SUBNET,
    DERIVE_RDS_PUBLIC_ENDPOINT,
    DERIVE_ALL_CANDIDATES,
)


class LbPublicNode:
    """An internet-facing LB has a public node in every enabled subnet (V-010)."""

    hop_id = "lb_public_node"

    def evaluate(self, ctx: AnalysisContext, inp: HopInput) -> HopOutcome:
        lb = ctx.node(inp.refs["lb"])
        if lb is None or lb.type != NodeType.LOAD_BALANCER:
            return unknown(inp, "load balancer not collected")
        ip_type = lb.properties.ip_address_type
        if inp.family == Family.IPV4:
            ok = ip_type in (LbIpAddressType.IPV4, LbIpAddressType.DUALSTACK)
        else:
            ok = ip_type in (
                LbIpAddressType.DUALSTACK,
                LbIpAddressType.DUALSTACK_WITHOUT_PUBLIC_IPV4,
            )
        evidence = [
            api("elbv2:DescribeLoadBalancers", "LoadBalancers[].IpAddressType", inp.region),
            derivation(
                DERIVE_LB_NODE_PER_SUBNET,
                inp.region,
                [
                    {"ref_type": "relationship", "id": inp.refs["lb_in_subnet"], "field": None},
                    {"ref_type": "node_property", "id": lb.id, "field": "properties.scheme"},
                ],
            ),
        ]
        return single(inp, HopResult.PASS if ok else HopResult.FAIL, lb.id, evidence)


class Listener:
    hop_id = "listener"

    def evaluate(self, ctx: AnalysisContext, inp: HopInput) -> HopOutcome:
        return single(
            inp,
            HopResult.PASS,
            inp.refs["lb"],
            [api("elbv2:DescribeListeners", "Listeners[].Port", inp.region)],
        )


class ListenerRuleCondition:
    """A source-ip condition without /0 blocks the representative address (§7.3)."""

    hop_id = "listener_rule_condition"

    def evaluate(self, ctx: AnalysisContext, inp: HopInput) -> HopOutcome:
        values: list[str] = list(inp.options.get("source_ip") or [])
        evidence = [api("elbv2:DescribeRules", "Rules[].Conditions[]", inp.region)]
        if not values or any(is_any(v, inp.family) for v in values):
            return single(inp, HopResult.PASS, inp.refs["lb"], evidence)
        out = single(inp, HopResult.FAIL, inp.refs["lb"], evidence)
        out.restricted_sources = sorted(values)
        return out


class WeightedForward:
    hop_id = "weighted_forward"

    def evaluate(self, ctx: AnalysisContext, inp: HopInput) -> HopOutcome:
        weight = inp.options.get("weight", 1)
        return single(
            inp,
            HopResult.FAIL if weight == 0 else HopResult.PASS,
            inp.refs["lb"],
            [
                api(
                    "elbv2:DescribeRules",
                    "Rules[].Actions[].ForwardConfig.TargetGroups[].Weight",
                    inp.region,
                )
            ],
        )


class TargetResolution:
    hop_id = "target_resolution"

    def evaluate(self, ctx: AnalysisContext, inp: HopInput) -> HopOutcome:
        rel = ctx.rels.get(inp.refs.get("targets_rel", ""))
        if rel is None:
            return unknown(
                inp, inp.options.get("why", "target could not be resolved"), inp.refs.get("tg")
            )
        target = ctx.node(rel.target)
        evidence = [e.model_dump(mode="json") for e in rel.evidence]
        if target is None or target.type == NodeType.EXTERNAL_TARGET:
            out = single(inp, HopResult.UNKNOWN, rel.target, evidence)
            out.missing_data.append("target is outside the scanned VPC")
            return out
        return single(inp, HopResult.PASS, target.id, evidence)


class RdsPublicEndpoint:
    hop_id = "rds_public_endpoint"

    def evaluate(self, ctx: AnalysisContext, inp: HopInput) -> HopOutcome:
        rds = ctx.node(inp.refs["rds"])
        if rds is None or rds.type != NodeType.RDS_INSTANCE:
            return unknown(inp, "RDS instance not collected")
        # VERIFY: V-014 — PubliclyAccessible means a public endpoint (confidence handled in 2a-2).
        ok = rds.properties.publicly_accessible
        evidence = [
            derivation(
                DERIVE_RDS_PUBLIC_ENDPOINT,
                inp.region,
                [
                    {
                        "ref_type": "node_property",
                        "id": rds.id,
                        "field": "properties.publicly_accessible",
                    },
                ],
            )
        ]
        return single(inp, HopResult.PASS if ok else HopResult.FAIL, rds.id, evidence)


def lb_subnet_rel(ctx: AnalysisContext, lb_id: str, subnet_id: str) -> str:
    rel = next(r for r in ctx.targets(lb_id, K.LB_IN_SUBNET) if r.target == subnet_id)
    return rel.id
