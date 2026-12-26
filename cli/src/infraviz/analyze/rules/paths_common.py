"""Turning a path into findings: pass ports -> exposure, unknown ports -> potential (SPEC §7.3)."""

from __future__ import annotations

from collections.abc import Callable

from infraviz.analyze.confidence import ConfidenceInput
from infraviz.analyze.context import AnalysisContext
from infraviz.analyze.rules.base import LIMIT_CONFIG, Draft, lower
from infraviz.schema.enums import (
    Category,
    DecisionBasis,
    ExposureType,
    HopResult,
    NodeType,
    Severity,
)
from infraviz.schema.models import Hop, Path

Ranges = list[tuple[int, int]]


def ranges(path: Path, verdict: HopResult) -> Ranges:
    return [(s.port_range[0], s.port_range[1]) for s in path.segments if s.verdict == verdict]


def hops_with(path: Path, result: HopResult, within: Ranges) -> list[Hop]:
    out = []
    for h in path.hops:
        if any(
            s.result == result and s.port_range[0] <= hi and s.port_range[1] >= lo
            for s in h.segments
            for lo, hi in within
        ):
            out.append(h)
    return out


def describe(path: Path, rs: Ranges) -> str:
    ports = ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in rs)
    family = "IPv6" if path.source.family and path.source.family.value == "ipv6" else "IPv4"
    return f"{path.protocol.value.upper()} {ports} ({family})"


def appliance(ctx: AnalysisContext, path: Path) -> bool:
    for h in path.hops:
        if h.hop == "route_to_internet":
            node = ctx.node(h.node)
            if node is not None and node.type == NodeType.SUBNET:
                rs = node.properties.routing_summary
                if rs is not None and rs.has_more_specific_routes_to_appliances:
                    return True
        for c in h.candidates:
            node = ctx.node(c.subnet_id)
            if node is not None and node.type == NodeType.SUBNET:
                rs = node.properties.routing_summary
                if rs is not None and rs.has_more_specific_routes_to_appliances:
                    return True
    return False


def attribute_unknown(path: Path) -> bool:
    return any("§13-6" in m for h in path.hops for m in h.missing_data)


def path_drafts(
    ctx: AnalysisContext,
    path: Path,
    resource_ids: list[str],
    severity: Callable[[Ranges], Severity],
    what: str,
) -> list[Draft]:
    """Exposure for pass ports, potential exposure for unknown ports. Blocked ports: nothing."""
    out = []
    dest = ctx.node(path.destination.node)
    region = dest.region if dest is not None else None
    common = {
        "appliance_route": appliance(ctx, path),
        "attribute_unknown": attribute_unknown(path),
    }
    passing = ranges(path, HopResult.PASS)
    if passing:
        decisive = path.hops
        out.append(
            Draft(
                category=Category.CONFIGURATION_EXPOSURE,
                exposure_type=ExposureType.NETWORK_REACHABILITY,
                severity=severity(passing),
                resource_ids=resource_ids,
                title=f"{what} reachable from the internet on {describe(path, passing)}",
                basis=(
                    DecisionBasis.ALL_HOPS_PASS
                    if len(passing) == len(path.segments)
                    else DecisionBasis.PARTIAL_SEGMENTS
                ),
                region=region,
                path=path,
                decisive_hops=[h.hop for h in decisive],
                failed_hops=[
                    h.hop for h in hops_with(path, HopResult.FAIL, ranges(path, HopResult.FAIL))
                ],
                evidence=[e.model_dump(mode="json") for h in decisive for e in h.evidence],
                missing_data=sorted({m for h in path.hops for m in h.missing_data}),
                limitations=[LIMIT_CONFIG],
                confidence=ConfidenceInput(
                    derived_decisive_evidence=any(
                        e.type.value == "derivation" for h in decisive for e in h.evidence
                    ),
                    **common,
                ),
            )
        )
    unknown_rs = ranges(path, HopResult.UNKNOWN)
    if unknown_rs:
        unknown_hops = hops_with(path, HopResult.UNKNOWN, unknown_rs)
        out.append(
            Draft(
                category=Category.POTENTIAL_EXPOSURE,
                exposure_type=ExposureType.NETWORK_REACHABILITY,
                severity=lower(severity(unknown_rs)),
                resource_ids=resource_ids,
                title=f"{what} may be reachable from the internet on {describe(path, unknown_rs)}",
                basis=DecisionBasis.UNKNOWN_HOPS,
                region=region,
                path=path,
                decisive_hops=[h.hop for h in path.hops if h not in unknown_hops],
                unknown_hops=[h.hop for h in unknown_hops],
                evidence=[e.model_dump(mode="json") for h in path.hops for e in h.evidence],
                missing_data=sorted({m for h in path.hops for m in h.missing_data}),
                limitations=[LIMIT_CONFIG],
                confidence=ConfidenceInput(
                    unknown_hops=len(unknown_hops),
                    derived_decisive_evidence=any(
                        e.type.value == "derivation"
                        for h in path.hops
                        if h not in unknown_hops
                        for e in h.evidence
                    ),
                    **common,
                ),
            )
        )
    return out
