"""Network hops: public_address, route_to_internet, nacl_inbound, nacl_return, security_group
(SPEC §7.3-§7.5, §7.6.1)."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from infraviz.analyze.context import AnalysisContext, Network, is_any, net, short_id
from infraviz.analyze.hops.base import (
    HopInput,
    HopOutcome,
    Source,
    api,
    onto_path,
    single,
    unknown,
)
from infraviz.analyze.segments import PORT_MAX, PORT_MIN, Segment, from_intervals, merge, uniform
from infraviz.schema.enums import Family, HopResult, NodeType, RouteTargetType
from infraviz.schema.enums import Protocol as Proto
from infraviz.schema.enums import RelationshipKind as K
from infraviz.schema.models import NaclEntry, Node, SgRule

E = "ec2"


def _proto_matches(rule_protocol: str, protocol: Proto) -> bool | None:
    """True/False for TCP/UDP matching; None when the rule is for another protocol."""
    p = rule_protocol.lower()
    if p in ("-1", "all"):
        return True
    if p in ("6", "tcp"):
        return protocol == Proto.TCP
    if p in ("17", "udp"):
        return protocol == Proto.UDP
    return None


# ----------------------------------------------------------------------------- public_address


class PublicAddress:
    hop_id = "public_address"

    def evaluate(self, ctx: AnalysisContext, inp: HopInput) -> HopOutcome:
        eni = ctx.node(inp.refs["eni"])
        if eni is None or eni.type != NodeType.ENI:
            return unknown(inp, "network interface not collected")
        props = eni.properties
        if inp.family == Family.IPV4:
            ok = props.public_ipv4 is not None
            field_path = "NetworkInterfaces[].Association.PublicIp"
        else:
            # IPv6 addresses are treated as global unicast (SPEC §13-8).
            ok = bool(props.ipv6_addresses)
            field_path = "NetworkInterfaces[].Ipv6Addresses[].Ipv6Address"
        return single(
            inp,
            HopResult.PASS if ok else HopResult.FAIL,
            eni.id,
            [api("ec2:DescribeNetworkInterfaces", field_path, inp.region)],
        )


# ----------------------------------------------------------------------------- route_to_internet


class RouteToInternet:
    hop_id = "route_to_internet"

    def evaluate(self, ctx: AnalysisContext, inp: HopInput) -> HopOutcome:
        subnet = ctx.node(inp.refs["subnet"])
        if subnet is None or subnet.type != NodeType.SUBNET:
            return unknown(inp, "subnet not collected")
        miss = ctx.missing(E, inp.region, "DescribeRouteTables")
        rs = subnet.properties.routing_summary
        if rs is None or miss:
            return unknown(
                inp, miss or f"route table for {short_id(subnet.id)} not resolved", subnet.id
            )
        default = rs.ipv4_default if inp.family == Family.IPV4 else rs.ipv6_default
        rt_rel = ctx.one(subnet.id, K.SUBNET_ROUTE_TABLE)
        evidence = [e.model_dump(mode="json") for e in (rt_rel.evidence if rt_rel else [])]
        evidence.append(api("ec2:DescribeRouteTables", "RouteTables[].Routes[]", inp.region))
        if default is None or default.state == "blackhole":
            result = HopResult.FAIL
        elif default.target_type == RouteTargetType.INTERNET_GATEWAY:
            result = HopResult.PASS if default.state == "active" else HopResult.UNKNOWN
        elif default.target_type in (
            RouteTargetType.NAT_GATEWAY,
            RouteTargetType.EGRESS_ONLY_INTERNET_GATEWAY,
        ):
            result = HopResult.FAIL
        else:
            # Responses would leave through another path (TGW, appliance, peering): asymmetric,
            # so the connection cannot be judged (SPEC §7.6.1).
            result = HopResult.UNKNOWN
        out = single(inp, result, subnet.id, evidence)
        if rs.has_more_specific_routes_to_appliances:
            out.flags.add("appliance_route")
        if result == HopResult.UNKNOWN:
            target = default.target_type.value if default else "nothing"
            out.missing_data.append(f"default route of {short_id(subnet.id)} goes to {target}")
        return out


# ----------------------------------------------------------------------------- NACL (§7.4)


def _nacl_for(ctx: AnalysisContext, subnet_id: str) -> tuple[Node | None, Any]:
    rel = ctx.one(subnet_id, K.SUBNET_NETWORK_ACL)
    return (ctx.node(rel.target) if rel else None), rel


def _entries(acl: Node, family: Family, egress: bool) -> list[NaclEntry]:
    out = []
    for e in acl.properties.entries:  # type: ignore[union-attr]
        cidr = e.cidr_v4 if family == Family.IPV4 else e.cidr_v6
        if e.egress == egress and cidr:
            out.append(e)
    return sorted(out, key=lambda e: e.rule_number)


def _entry_cidr(e: NaclEntry, family: Family) -> str | None:
    return e.cidr_v4 if family == Family.IPV4 else e.cidr_v6


def _match(cidr: str | None, family: Family, peer: Network | None) -> bool | None:
    """Does a NACL entry's CIDR match the peer? None = partially overlaps (cannot tell)."""
    if peer is None:  # representative internet address
        return is_any(cidr, family)
    n = net(cidr)
    if n is None or n.version != peer.version:
        return False
    if peer.subnet_of(n):  # type: ignore[arg-type]
        return True
    return None if n.overlaps(peer) else False


def nacl_segments(
    entries: list[NaclEntry],
    family: Family,
    protocol: Proto,
    lo: int,
    hi: int,
    peer: Network | None,
) -> tuple[list[Segment], list[dict[str, Any]]]:
    """First-match evaluation per port sub-interval. Returns (segments, partial_ranges)."""
    relevant = [(e, _proto_matches(e.protocol, protocol)) for e in entries]
    relevant_entries = [e for e, m in relevant if m]
    cuts = {lo, hi + 1}
    for e in relevant_entries:
        a, b = e.port_range if e.port_range else (PORT_MIN, PORT_MAX)
        cuts |= {x for x in (a, b + 1) if lo <= x <= hi + 1}
    points = sorted(cuts)
    segments: list[Segment] = []
    partial: dict[tuple[str, int], dict[str, Any]] = {}
    for start, end in zip(points, points[1:], strict=False):
        result = HopResult.FAIL  # implicit deny when no entry matches (V-018)
        for e in relevant_entries:
            a, b = e.port_range if e.port_range else (PORT_MIN, PORT_MAX)
            if not a <= start <= b:
                continue
            cidr = _entry_cidr(e, family)
            m = _match(cidr, family, peer)
            if m is True:
                result = HopResult.PASS if e.action.value == "allow" else HopResult.FAIL
                break
            if m is None:
                result = HopResult.UNKNOWN
                break
            if peer is None and cidr:
                partial[(cidr, e.rule_number)] = {
                    "cidr": cidr,
                    "action": e.action.value,
                    "rule_number": e.rule_number,
                }
        segments.append(Segment(start, end - 1, result))
    return merge(segments), [partial[k] for k in sorted(partial, key=lambda k: k[1])]


def _peers(source: Source, family: Family) -> list[Network | None]:
    if source.kind == "internet":
        return [None]
    want = 4 if family == Family.IPV4 else 6
    return [c for c in source.cidrs if c.version == want]


def _across_peers(per_peer: list[list[Segment]], lo: int, hi: int) -> list[Segment]:
    """All peers pass -> pass, all fail -> fail, mixed or unknown -> unknown."""
    if not per_peer:
        return uniform(lo, hi, HopResult.UNKNOWN)
    cuts = {lo, hi + 1} | {x for segs in per_peer for s in segs for x in (s.lo, s.hi + 1)}
    points = sorted(c for c in cuts if lo <= c <= hi + 1)
    out = []
    for a, b in zip(points, points[1:], strict=False):
        results = {next(s.result for s in segs if s.lo <= a <= s.hi) for segs in per_peer}
        out.append(Segment(a, b - 1, results.pop() if len(results) == 1 else HopResult.UNKNOWN))
    return merge(out)


class NaclInbound:
    hop_id = "nacl_inbound"

    def evaluate(self, ctx: AnalysisContext, inp: HopInput) -> HopOutcome:
        acl, rel = _nacl_for(ctx, inp.refs["subnet"])
        miss = ctx.missing(E, inp.region, "DescribeNetworkAcls")
        if acl is None or miss:
            return unknown(inp, miss or "no network ACL association collected for the subnet")
        lo, hi = inp.ports
        entries = _entries(acl, inp.family, egress=inp.direction == "outbound")
        results, partial = [], []
        for peer in _peers(inp.source, inp.family):
            segs, part = nacl_segments(entries, inp.family, inp.protocol, lo, hi, peer)
            results.append(segs)
            partial += part
        segs = onto_path(inp, _across_peers(results, lo, hi))
        evidence = [e.model_dump(mode="json") for e in rel.evidence] + [
            api("ec2:DescribeNetworkAcls", "NetworkAcls[].Entries[]", inp.region)
        ]
        return HopOutcome(segs, node=acl.id, evidence=evidence, partial_ranges=partial)


class NaclReturn:
    """Responses leave through the same subnet's NACL to the client's ephemeral ports (§7.4)."""

    hop_id = "nacl_return"

    def evaluate(self, ctx: AnalysisContext, inp: HopInput) -> HopOutcome:
        acl, rel = _nacl_for(ctx, inp.refs["subnet"])
        miss = ctx.missing(E, inp.region, "DescribeNetworkAcls")
        if acl is None or miss:
            return unknown(inp, miss or "no network ACL association collected for the subnet")
        e_lo, e_hi = ctx.ephemeral
        entries = _entries(acl, inp.family, egress=inp.direction == "inbound")
        per_peer = [
            nacl_segments(entries, inp.family, inp.protocol, e_lo, e_hi, peer)[0]
            for peer in _peers(inp.source, inp.family)
        ]
        combined = _across_peers(per_peer, e_lo, e_hi)
        results = {s.result for s in combined}
        if results == {HopResult.PASS}:
            result = HopResult.PASS
        elif results == {HopResult.FAIL}:
            result = HopResult.FAIL
        else:
            result = HopResult.UNKNOWN
        out = single(
            inp,
            result,
            acl.id,
            [e.model_dump(mode="json") for e in rel.evidence]
            + [api("ec2:DescribeNetworkAcls", "NetworkAcls[].Entries[]", inp.region)],
        )
        if result == HopResult.UNKNOWN:
            allowed = [f"{s.lo}-{s.hi}" for s in combined if s.result == HopResult.PASS]
            out.missing_data.append(
                f"return traffic allowed only on ports {', '.join(allowed) or 'none'} of the "
                f"assumed client range {e_lo}-{e_hi}"
            )
        return out


# ----------------------------------------------------------------------------- security groups


def _rule_ports(rule: SgRule) -> tuple[int, int]:
    if rule.from_port is None or rule.from_port < 0:
        return PORT_MIN, PORT_MAX
    return rule.from_port, rule.to_port if rule.to_port is not None else rule.from_port


def sg_intervals(
    ctx: AnalysisContext,
    sgs: Iterable[Node],
    family: Family,
    protocol: Proto,
    source: Source,
    region: str | None,
    nlb_mode: bool = False,
) -> tuple[list[tuple[int, int]], list[tuple[int, int]], list[str], list[str]]:
    """(allowed, unknown, restricted_sources, missing_data) port intervals from ingress rules."""
    allowed: list[tuple[int, int]] = []
    unknown_: list[tuple[int, int]] = []
    restricted: set[str] = set()
    missing: list[str] = []
    want = 4 if family == Family.IPV4 else 6
    for sg in sgs:
        for rule in sg.properties.ingress:  # type: ignore[union-attr]
            if not _proto_matches(rule.protocol, protocol):
                continue
            ports = _rule_ports(rule)
            for s in rule.sources:
                verdict = _source_verdict(
                    ctx, s.kind.value, s.value, want, family, source, region, restricted, missing
                )
                if (
                    verdict == "allow"
                    and nlb_mode
                    and source.kind == "cidrs"
                    and not is_any(s.value, family)
                ):
                    verdict = "unknown"  # client IP may be preserved (SPEC §13-6)
                if verdict == "allow":
                    allowed.append(ports)
                elif verdict == "unknown":
                    unknown_.append(ports)
    return allowed, unknown_, sorted(restricted), missing


def _source_verdict(
    ctx: AnalysisContext,
    kind: str,
    value: str,
    want: int,
    family: Family,
    source: Source,
    region: str | None,
    restricted: set[str],
    missing: list[str],
) -> str:
    if kind in ("cidr_v4", "cidr_v6"):
        n = net(value)
        if n is None or n.version != want:
            return "no"
        if n.prefixlen == 0:
            return "allow"
        if source.kind == "internet":
            restricted.add(value)
            return "no"
        peers = [c for c in source.cidrs if c.version == want]
        return "allow" if peers and all(p.subnet_of(n) for p in peers) else "no"  # type: ignore[arg-type]
    if kind == "sg":
        return "allow" if source.kind == "cidrs" and value in source.sg_ids else "no"
    if kind == "prefix_list":
        pl = ctx.prefix_lists.get((region or "", value))
        if pl is None or pl.entries is None:
            missing.append(f"prefix list {value} entries not collected")
            return "unknown"
        nets = [n for n in (net(e) for e in pl.entries) if n is not None and n.version == want]
        if any(n.prefixlen == 0 for n in nets):
            return "allow"
        if source.kind == "internet":
            if nets:
                restricted.add(value)
            return "no"
        peers = [c for c in source.cidrs if c.version == want]
        return "allow" if peers and all(any(p.subnet_of(n) for n in nets) for p in peers) else "no"  # type: ignore[arg-type]
    return "no"


class SecurityGroup:
    hop_id = "security_group"

    def evaluate(self, ctx: AnalysisContext, inp: HopInput) -> HopOutcome:
        holder = inp.refs["sg_holder"]
        rels = ctx.targets(holder, K.USES_SECURITY_GROUP)
        sgs = [n for n in (ctx.node(r.target) for r in rels) if n is not None]
        miss = ctx.missing(E, inp.region, "DescribeSecurityGroups")
        expected = _expected_sg_count(ctx.node(holder))
        if miss or len(sgs) < expected:
            return unknown(
                inp, miss or "a security group of the resource was not collected", holder
            )
        lo, hi = inp.ports
        allowed, unknown_, restricted, missing = sg_intervals(
            ctx,
            sgs,
            inp.family,
            inp.protocol,
            inp.source,
            inp.region,
            nlb_mode=bool(inp.options.get("nlb_mode")),
        )
        segs = onto_path(inp, from_intervals(lo, hi, allowed, unknown_))
        out = HopOutcome(
            segs,
            node=holder,
            restricted_sources=restricted,
            missing_data=missing,
            evidence=[
                api("ec2:DescribeSecurityGroups", "SecurityGroups[].IpPermissions[]", inp.region)
            ],
        )
        if inp.options.get("nlb_mode") and any(s.result == HopResult.UNKNOWN for s in segs):
            out.flags.add("attribute_unknown")
            out.missing_data.append("NLB client IP preservation not collected (SPEC §13-6)")
        return out


def _expected_sg_count(node: Node | None) -> int:
    if node is None:
        return 0
    ids = getattr(node.properties, "security_group_ids", None)
    if ids is None:
        ids = getattr(node.properties, "vpc_security_group_ids", None) or []
    return len(ids)
