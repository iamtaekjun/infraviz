"""planner lb_inbound (SPEC §7.6.2): internet -> LB node per AZ, then rule -> TG -> target.

LB-managed ENIs are never mapped. The frontend relies on the fact that an internet-facing LB
has a public node in each enabled subnet (DERIVE-LB-NODE-PER-SUBNET, V-010).
Rules are evaluated independently; priority shadowing is not analysed (SPEC §14).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from functools import partial
from typing import Any

from infraviz.analyze.context import AnalysisContext, Note, net, short_id
from infraviz.analyze.hops.base import HopInput, HopOutcome, Source, single, unknown
from infraviz.analyze.hops.lb import lb_subnet_rel
from infraviz.analyze.paths import PathCandidate, Step, step
from infraviz.schema.enums import (
    Family,
    HopResult,
    LbIpAddressType,
    LbScheme,
    LbType,
    ListenerActionType,
    NodeType,
    PathType,
)
from infraviz.schema.enums import Protocol as Proto
from infraviz.schema.enums import RelationshipKind as K
from infraviz.schema.models import (
    Ec2InstanceNode,
    Listener,
    ListenerRule,
    LoadBalancerNode,
    Node,
    Relationship,
    SubnetNode,
    TargetGroupNode,
)

LISTENER_PROTOCOLS = {
    "HTTP": [Proto.TCP],
    "HTTPS": [Proto.TCP],
    "TLS": [Proto.TCP],
    "TCP": [Proto.TCP],
    "UDP": [Proto.UDP],
    "TCP_UDP": [Proto.TCP, Proto.UDP],
}
AUTH = (ListenerActionType.AUTHENTICATE_OIDC, ListenerActionType.AUTHENTICATE_COGNITO)


def _discriminator(rel: Relationship) -> str:
    prefix = f"rel:{rel.category.value}:{rel.kind.value}:{rel.source}:{rel.target}"
    return rel.id[len(prefix) + 1 :] if rel.id.startswith(prefix + ":") else ""


def _rules(listener: Listener) -> list[ListenerRule]:
    if listener.rules:
        return listener.rules
    return [
        ListenerRule(
            arn=listener.arn, priority="default", conditions=[], actions=listener.default_actions
        )
    ]


def _source_ip(rule: ListenerRule) -> list[str]:
    values: list[str] = []
    for c in rule.conditions:
        if c.field == "source-ip":
            values += c.values
            extra = (c.model_extra or {}).get("SourceIpConfig") or {}
            values += extra.get("Values", [])
    return sorted(set(values))


def _conditions_summary(rule: ListenerRule) -> str | None:
    parts = []
    for c in rule.conditions:
        if c.field == "source-ip":
            continue
        values = c.values or [str(v) for v in (c.model_extra or {}).values()]
        parts.append(f"{c.field}={','.join(values)}")
    return "; ".join(parts) or None


class LbInbound:
    path_type = PathType.INTERNET_INBOUND
    planner_id = "lb_inbound"

    def candidates(self, ctx: AnalysisContext) -> Iterable[PathCandidate]:
        frontend: list[PathCandidate] = []
        backend: list[PathCandidate] = []
        for lb in sorted(
            (n for n in ctx.nodes.values() if n.type == NodeType.LOAD_BALANCER), key=lambda n: n.id
        ):
            if not isinstance(lb, LoadBalancerNode):
                continue
            p = lb.properties
            if p.scheme != LbScheme.INTERNET_FACING:
                continue
            if p.lb_type == LbType.GATEWAY:
                ctx.notes.append(
                    Note(
                        lb.region,
                        "fixed_scope",
                        f"{lb.id}: Gateway Load Balancer paths are not evaluated",
                    )
                )
                continue
            f, b = self._for_lb(ctx, lb)
            frontend += f
            backend += b
        if len(frontend) + len(backend) > ctx.max_paths:
            backend = self._reduce(backend)
            ctx.notes.append(
                Note(
                    None,
                    "path_limit",
                    f"more than {ctx.max_paths} paths; backend paths keep one "
                    "target per target group",
                )
            )
        return frontend + backend

    @staticmethod
    def _reduce(backend: list[PathCandidate]) -> list[PathCandidate]:
        seen: set[tuple[Any, ...]] = set()
        out = []
        for c in sorted(backend, key=lambda c: (c.key[:-1], str(c.key[-1]))):
            group = c.key[:-1]  # everything except the target
            if group not in seen:
                seen.add(group)
                out.append(c)
        return out

    def _for_lb(
        self, ctx: AnalysisContext, lb: LoadBalancerNode
    ) -> tuple[list[PathCandidate], list[PathCandidate]]:
        p = lb.properties
        families = [Family.IPV4]
        if p.ip_address_type in (
            LbIpAddressType.DUALSTACK,
            LbIpAddressType.DUALSTACK_WITHOUT_PUBLIC_IPV4,
        ):
            families.append(Family.IPV6)
        subnets = [r.target for r in ctx.targets(lb.id, K.LB_IN_SUBNET)]
        lb_sgs = frozenset(short_id(r.target) for r in ctx.targets(lb.id, K.USES_SECURITY_GROUP))
        lb_cidrs = tuple(
            n
            for n in (net(getattr(ctx.nodes[s].properties, "cidr_ipv4", None)) for s in subnets)
            if n is not None
        )
        target_source = Source("cidrs", lb_cidrs, lb_sgs)
        nlb = p.lb_type == LbType.NETWORK
        frontend, backend = [], []
        for subnet in subnets:
            subnet_node = ctx.nodes[subnet]
            az = subnet_node.properties.az if isinstance(subnet_node, SubnetNode) else ""
            for family in families:
                for listener in p.listeners:
                    for proto in LISTENER_PROTOCOLS.get(listener.protocol.upper(), []):
                        front = self._front_steps(ctx, lb, subnet, family, proto, listener)
                        rules = _rules(listener)
                        terminates = not any(
                            a.type == ListenerActionType.FORWARD for r in rules for a in r.actions
                        )
                        frontend.append(
                            PathCandidate(
                                planner=self.planner_id,
                                family=family,
                                protocol=proto,
                                lo=listener.port,
                                hi=listener.port,
                                destination=lb.id,
                                key=(az, listener.arn),
                                steps=front,
                                via={"az": az, "listener": listener.arn},
                                attributes={"terminates_at_listener": terminates},
                            )
                        )
                        backend += self._backend(
                            ctx, lb, az, family, proto, listener, rules, front, target_source, nlb
                        )
        return frontend, backend

    def _front_steps(
        self,
        ctx: AnalysisContext,
        lb: LoadBalancerNode,
        subnet: str,
        family: Family,
        proto: Proto,
        listener: Listener,
    ) -> list[Step]:
        port = listener.port

        def inp(hop: str, **refs: str) -> HopInput:
            return HopInput(
                hop,
                family,
                proto,
                port,
                port,
                Source.internet(),
                lb.region,
                refs={"lb": lb.id, **refs},
            )

        sg_step = (
            step("security_group", inp("security_group", sg_holder=lb.id))
            if lb.properties.sg_enforced
            else Step(
                "security_group",
                partial(fixed, inp("security_group"), HopResult.NOT_APPLICABLE, None),
            )
        )
        return [
            step(
                "lb_public_node",
                inp("lb_public_node", lb_in_subnet=lb_subnet_rel(ctx, lb.id, subnet)),
            ),
            step("route_to_internet", inp("route_to_internet", subnet=subnet)),
            step("nacl_inbound", inp("nacl_inbound", subnet=subnet)),
            step("nacl_return", inp("nacl_return", subnet=subnet)),
            sg_step,
            step("listener", inp("listener")),
        ]

    def _backend(
        self,
        ctx: AnalysisContext,
        lb: LoadBalancerNode,
        az: str,
        family: Family,
        proto: Proto,
        listener: Listener,
        rules: list[ListenerRule],
        front: list[Step],
        target_source: Source,
        nlb: bool,
    ) -> list[PathCandidate]:
        out = []
        port = listener.port
        for rule in rules:
            source_ip = _source_ip(rule)
            needs_auth = any(a.type in AUTH for a in rule.actions)
            for action in rule.actions:
                if action.type != ListenerActionType.FORWARD or action.forward is None:
                    continue
                for tgw in action.forward.target_groups:
                    tg = ctx.node(tgw.arn)
                    if not isinstance(tg, TargetGroupNode):
                        continue
                    rule_steps = [
                        step(
                            "listener_rule_condition",
                            HopInput(
                                "listener_rule_condition",
                                family,
                                proto,
                                port,
                                port,
                                Source.internet(),
                                lb.region,
                                refs={"lb": lb.id},
                                options={"source_ip": source_ip},
                            ),
                        ),
                        step(
                            "weighted_forward",
                            HopInput(
                                "weighted_forward",
                                family,
                                proto,
                                port,
                                port,
                                Source.internet(),
                                lb.region,
                                refs={"lb": lb.id},
                                options={"weight": tgw.weight},
                            ),
                        ),
                    ]
                    via = {
                        "az": az,
                        "listener": listener.arn,
                        "rule_priority": rule.priority,
                        "action_order": action.order,
                        "target_group": tg.id,
                        "conditions_summary": _conditions_summary(rule),
                    }
                    attrs = {"requires_authentication": needs_auth}
                    for target_id, target_steps in self._targets(
                        ctx, lb, tg, proto, port, target_source, nlb
                    ):
                        out.append(
                            PathCandidate(
                                planner=self.planner_id,
                                family=family,
                                protocol=proto,
                                lo=port,
                                hi=port,
                                destination=target_id,
                                key=(az, listener.arn, rule.arn, action.order, tg.id, target_id),
                                steps=front + rule_steps + target_steps,
                                via=via,
                                attributes=attrs,
                                backend=True,
                            )
                        )
        return out

    def _targets(
        self,
        ctx: AnalysisContext,
        lb: Node,
        tg: TargetGroupNode,
        proto: Proto,
        port: int,
        source: Source,
        nlb: bool,
    ) -> list[tuple[str, list[Step]]]:
        out = []
        tg_port = tg.properties.port
        for rel in ctx.targets(tg.id, K.TARGETS):
            disc = _discriminator(rel)
            target_port = int(disc) if disc.isdigit() else (tg_port or port)
            out.append(
                (
                    rel.target,
                    self._target_steps(ctx, lb, tg, rel, proto, port, target_port, source, nlb),
                )
            )
        for u in ctx.unresolved.get(tg.id, []):
            if u.expected_kind != "targets":
                continue
            why = f"target {u.id.rsplit(':', 1)[-1]} unresolved ({u.reason.value})"
            inp = HopInput(
                "target_resolution",
                Family.IPV4,
                proto,
                port,
                port,
                source,
                lb.region,
                refs={"tg": tg.id},
                options={"why": why},
            )
            na = [
                Step(h, partial(fixed, inp, HopResult.UNKNOWN, why))
                for h in ("target_nacl_inbound", "target_nacl_return", "target_security_group")
            ]
            out.append((tg.id, [step("target_resolution", inp)] + na))
        return out

    def _target_steps(
        self,
        ctx: AnalysisContext,
        lb: Node,
        tg: Node,
        rel: Relationship,
        proto: Proto,
        port: int,
        target_port: int,
        source: Source,
        nlb: bool,
    ) -> list[Step]:
        # LB -> target traffic is evaluated over IPv4 (docs/QUESTIONS.md Q-024).
        def inp(hop: str, **refs: str) -> HopInput:
            return HopInput(
                hop,
                Family.IPV4,
                proto,
                port,
                port,
                source,
                lb.region,
                eval_ports=(target_port, target_port),
                refs=refs,
                options={"nlb_mode": nlb},
            )

        resolution = step("target_resolution", inp("target_resolution", targets_rel=rel.id))
        target = ctx.node(rel.target)
        names = ("target_nacl_inbound", "target_nacl_return", "target_security_group")
        if target is None or target.type == NodeType.EXTERNAL_TARGET:
            return [resolution] + [
                Step(h, partial(fixed, inp(h), HopResult.UNKNOWN, "target outside the VPC"))
                for h in names
            ]
        if target.type == NodeType.LAMBDA_FUNCTION:
            return [resolution] + [
                Step(h, partial(fixed, inp(h), HopResult.NOT_APPLICABLE, None)) for h in names
            ]
        if target.type == NodeType.LOAD_BALANCER:
            why = "chained load balancer target is not evaluated"
            return [resolution] + [
                Step(h, partial(fixed, inp(h), HopResult.UNKNOWN, why)) for h in names
            ]
        eni = self._target_eni(ctx, target)
        if eni is None:
            why = "network interface of the target not collected"
            return [resolution] + [
                Step(h, partial(fixed, inp(h), HopResult.UNKNOWN, why)) for h in names
            ]
        subnet_rel = ctx.one(eni, K.ENI_IN_SUBNET)
        subnet = subnet_rel.target if subnet_rel else ""
        cross_zone = "NLB cross-zone setting not collected (SPEC §13-6)" if nlb else None
        steps = [
            resolution,
            Step("target_nacl_inbound", _flagged(inp("nacl_inbound", subnet=subnet), cross_zone)),
            Step("target_nacl_return", _flagged(inp("nacl_return", subnet=subnet), cross_zone)),
            step("target_security_group", inp("security_group", sg_holder=eni)),
        ]
        return steps

    @staticmethod
    def _target_eni(ctx: AnalysisContext, target: Node) -> str | None:
        if target.type == NodeType.ENI:
            return target.id
        if isinstance(target, Ec2InstanceNode):
            primary = ctx.by_short(target.region, target.properties.primary_eni_id)
            if primary is not None:
                return primary.id
            attached = ctx.sources(target.id, K.ENI_ATTACHED_TO)
            return attached[0].source if attached else None
        return None


def fixed(inp: HopInput, result: HopResult, why: str | None, ctx: AnalysisContext) -> HopOutcome:
    """A hop whose result is known without evaluation (not applicable, or unknown with reason)."""
    if result == HopResult.UNKNOWN:
        return unknown(inp, why or "not evaluated")
    return single(inp, result, inp.refs.get("lb"))


def _flagged(inp: HopInput, note: str | None) -> Callable[[AnalysisContext], HopOutcome]:
    from infraviz.analyze.hops import EVALUATORS

    ev = EVALUATORS[inp.hop_id]

    def run(ctx: AnalysisContext) -> HopOutcome:
        out = ev.evaluate(ctx, inp)
        if note:
            out.flags.add("attribute_unknown")
            out.missing_data.append(note)
        return out

    return run
