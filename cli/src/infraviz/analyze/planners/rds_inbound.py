"""planner rds_inbound (SPEC §7.6.3): internet -> RDS endpoint, candidate subnets evaluated."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from infraviz.analyze.context import AnalysisContext, Note
from infraviz.analyze.hops import EVALUATORS
from infraviz.analyze.hops.base import HopInput, HopOutcome, Source, derivation
from infraviz.analyze.hops.lb import DERIVE_ALL_CANDIDATES
from infraviz.analyze.paths import PathCandidate, Step, path_verdict, step
from infraviz.analyze.segments import Segment, combine, merge
from infraviz.schema.enums import Family, HopResult, NodeType, PathType
from infraviz.schema.enums import Protocol as Proto
from infraviz.schema.enums import RelationshipKind as K


def candidate_subnets(ctx: AnalysisContext, rds_id: str, az: str | None) -> list[str]:
    rds = ctx.nodes[rds_id]
    parent = ctx.node(rds.containment.parent)
    if az == getattr(rds.properties, "az", None) and parent and parent.type == NodeType.SUBNET:
        return [parent.id]  # placement already derived (DERIVE-RDS-SINGLE-SUBNET-AZ)
    out = []
    for rel in ctx.targets(rds_id, K.DB_SUBNET_GROUP_MEMBER):
        subnet = ctx.node(rel.target)
        if subnet is not None and subnet.type == NodeType.SUBNET and subnet.properties.az == az:
            out.append(subnet.id)
    return sorted(out)


def over_candidates(
    ctx: AnalysisContext,
    evaluator: str,
    base: HopInput,
    subnets: list[str],
    placement_evidence: list[dict[str, Any]],
) -> HopOutcome:
    ev = EVALUATORS[evaluator]
    if not subnets:
        o = ev.evaluate(
            ctx,
            HopInput(
                base.hop_id,
                base.family,
                base.protocol,
                base.lo,
                base.hi,
                base.source,
                base.region,
                refs={"subnet": ""},
            ),
        )
        o.segments = [Segment(base.lo, base.hi, HopResult.UNKNOWN)]
        o.missing_data = ["no candidate subnet for the RDS instance in this AZ"]
        return o
    outcomes = {
        s: ev.evaluate(
            ctx,
            HopInput(
                base.hop_id,
                base.family,
                base.protocol,
                base.lo,
                base.hi,
                base.source,
                base.region,
                refs={"subnet": s},
            ),
        )
        for s in subnets
    }
    if len(subnets) == 1:
        o = outcomes[subnets[0]]
        o.evidence = placement_evidence + o.evidence
        return o
    cuts = sorted({x for o in outcomes.values() for s in o.segments for x in (s.lo, s.hi + 1)})
    segs = []
    for a, b in zip(cuts, cuts[1:], strict=False):
        results = {
            next(s.result for s in o.segments if s.lo <= a <= s.hi) for o in outcomes.values()
        }
        segs.append(Segment(a, b - 1, results.pop() if len(results) == 1 else HopResult.UNKNOWN))
    agree = (
        all(s.result != HopResult.UNKNOWN for s in segs)
        or len({tuple(o.segments) for o in outcomes.values()}) == 1
    )
    merged = HopOutcome(merge(segs), node=None)
    merged.candidates = [
        {"subnet_id": s, "result": combine(x.result for x in o.segments).value}
        for s, o in outcomes.items()
    ]
    for o in outcomes.values():
        merged.missing_data += o.missing_data
        merged.partial_ranges += o.partial_ranges
    if agree:
        merged.evidence = [
            derivation(
                DERIVE_ALL_CANDIDATES,
                base.region,
                [{"ref_type": "node_property", "id": s, "field": "properties"} for s in subnets],
            )
        ]
    else:
        merged.missing_data.append("candidate subnets give different results")
    return merged


class RdsInbound:
    path_type = PathType.INTERNET_INBOUND
    planner_id = "rds_inbound"

    def candidates(self, ctx: AnalysisContext) -> Iterable[PathCandidate]:
        for rds in sorted(
            (n for n in ctx.nodes.values() if n.type == NodeType.RDS_INSTANCE), key=lambda n: n.id
        ):
            p = rds.properties
            if p.network_type and p.network_type.value == "DUAL":
                ctx.notes.append(
                    Note(
                        rds.region,
                        "fixed_scope",
                        f"{rds.id}: IPv6 path not evaluated (SPEC §13-16)",
                    )
                )
            if p.endpoint_port is None:
                ctx.notes.append(
                    Note(rds.region, "unsupported_resource", f"{rds.id}: endpoint port unknown")
                )
                continue
            c = self._candidate(ctx, rds.id, rds.region, p.az, p.endpoint_port)
            if p.multi_az and p.secondary_az:
                failover = self._candidate(ctx, rds.id, rds.region, p.secondary_az, p.endpoint_port)
                c.attributes["failover_verdict"] = path_verdict(ctx, failover)
            yield c

    def _candidate(
        self, ctx: AnalysisContext, rds: str, region: str | None, az: str | None, port: int
    ) -> PathCandidate:
        def base(hop: str) -> HopInput:
            return HopInput(
                hop,
                Family.IPV4,
                Proto.TCP,
                port,
                port,
                Source.internet(),
                region,
                refs={"rds": rds, "sg_holder": rds},
            )

        subnets = candidate_subnets(ctx, rds, az)
        placement = [
            e.model_dump(mode="json")
            for e in ctx.nodes[rds].containment.evidence
            if e.type.value == "derivation"
        ]

        def per_candidate(hop: str) -> Step:
            return Step(hop, lambda c: over_candidates(c, hop, base(hop), subnets, placement))

        return PathCandidate(
            planner=self.planner_id,
            family=Family.IPV4,
            protocol=Proto.TCP,
            lo=port,
            hi=port,
            destination=rds,
            key=(az,),
            steps=[
                step("rds_public_endpoint", base("rds_public_endpoint"), stop_on_fail=True),
                per_candidate("route_to_internet"),
                per_candidate("nacl_inbound"),
                per_candidate("nacl_return"),
                step("security_group", base("security_group")),
            ],
        )
