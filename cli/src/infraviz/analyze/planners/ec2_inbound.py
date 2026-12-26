"""planner ec2_inbound (SPEC §7.6.1): internet -> ENI of an EC2 instance."""

from __future__ import annotations

from collections.abc import Iterable

from infraviz.analyze.context import AnalysisContext, Note, is_any, short_id
from infraviz.analyze.hops.base import HopInput, Source
from infraviz.analyze.hops.network import sg_intervals
from infraviz.analyze.paths import PathCandidate, step
from infraviz.analyze.segments import union
from infraviz.schema.enums import Family, NodeType, PathType
from infraviz.schema.enums import Protocol as Proto
from infraviz.schema.enums import RelationshipKind as K

TCP_UDP = {"-1", "all", "6", "tcp", "17", "udp"}
ICMP = {"1", "icmp", "58", "icmpv6"}


class Ec2Inbound:
    path_type = PathType.INTERNET_INBOUND
    planner_id = "ec2_inbound"

    def candidates(self, ctx: AnalysisContext) -> Iterable[PathCandidate]:
        for eni in sorted(
            (n for n in ctx.nodes.values() if n.type == NodeType.ENI), key=lambda n: n.id
        ):
            att = ctx.one(eni.id, K.ENI_ATTACHED_TO)
            props = eni.properties
            if att is None or props.requester_managed or props.interface_type != "interface":
                continue
            subnet = ctx.one(eni.id, K.ENI_IN_SUBNET)
            if subnet is None:
                continue
            sgs = [
                n
                for n in (ctx.node(r.target) for r in ctx.targets(eni.id, K.USES_SECURITY_GROUP))
                if n is not None
            ]
            self._note_other_protocols(ctx, eni.region, sgs)
            for family in (Family.IPV4, Family.IPV6):
                for protocol in (Proto.TCP, Proto.UDP):
                    allowed, unknown_, _, _ = sg_intervals(
                        ctx, sgs, family, protocol, Source.internet(), eni.region
                    )
                    for lo, hi in union(allowed + unknown_):
                        yield self._candidate(
                            eni.id, att.target, subnet.target, eni.region, family, protocol, lo, hi
                        )

    def _candidate(
        self,
        eni: str,
        instance: str,
        subnet: str,
        region: str | None,
        family: Family,
        protocol: Proto,
        lo: int,
        hi: int,
    ) -> PathCandidate:
        def inp(hop: str, **refs: str) -> HopInput:
            return HopInput(hop, family, protocol, lo, hi, Source.internet(), region, refs=refs)

        return PathCandidate(
            planner=self.planner_id,
            family=family,
            protocol=protocol,
            lo=lo,
            hi=hi,
            destination=instance,
            key=(eni,),
            steps=[
                step("public_address", inp("public_address", eni=eni)),
                step("route_to_internet", inp("route_to_internet", subnet=subnet)),
                step("nacl_inbound", inp("nacl_inbound", subnet=subnet)),
                step("nacl_return", inp("nacl_return", subnet=subnet)),
                step("security_group", inp("security_group", sg_holder=eni)),
            ],
        )

    @staticmethod
    def _note_other_protocols(ctx: AnalysisContext, region: str | None, sgs: list) -> None:  # type: ignore[type-arg]
        for sg in sgs:
            for rule in sg.properties.ingress:
                p = rule.protocol.lower()
                if p in TCP_UDP or p in ICMP:
                    continue
                if any(is_any(s.value, f) for s in rule.sources for f in Family):
                    ctx.notes.append(
                        Note(
                            region,
                            "unsupported_protocol",
                            f"{short_id(sg.id)}: protocol {rule.protocol} open to the "
                            "internet is not path-evaluated",
                        )
                    )
