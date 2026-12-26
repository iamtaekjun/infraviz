"""HopEvaluator contract (SPEC §7.7).

Evaluators take the direction and the kind of source as input so later path types
(internet_outbound, internal, service) can reuse them unchanged.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from infraviz.analyze.context import AnalysisContext, Network
from infraviz.analyze.segments import Segment, combine, uniform
from infraviz.schema.enums import Family, HopResult
from infraviz.schema.enums import Protocol as Proto

Direction = Literal["inbound", "outbound"]


@dataclass(frozen=True)
class Source:
    """Who starts the connection: the representative internet address, or internal ranges."""

    kind: Literal["internet", "cidrs"]
    cidrs: tuple[Network, ...] = ()
    sg_ids: frozenset[str] = frozenset()  # security groups the source carries (SG references)

    @staticmethod
    def internet() -> Source:
        return Source("internet")


@dataclass(frozen=True)
class HopInput:
    hop_id: str
    family: Family
    protocol: Proto
    lo: int  # the path's port range
    hi: int
    source: Source
    region: str | None
    direction: Direction = "inbound"
    eval_ports: tuple[int, int] | None = None  # ports this hop checks, when not the path range
    refs: dict[str, str] = field(default_factory=dict)  # node / relationship ids the hop needs
    options: dict[str, Any] = field(default_factory=dict)

    @property
    def ports(self) -> tuple[int, int]:
        return self.eval_ports or (self.lo, self.hi)


@dataclass
class HopOutcome:
    segments: list[Segment]
    node: str | None = None
    evidence: list[dict[str, Any]] = field(default_factory=list)
    missing_data: list[str] = field(default_factory=list)
    partial_ranges: list[dict[str, Any]] = field(default_factory=list)
    candidates: list[dict[str, Any]] = field(default_factory=list)
    restricted_sources: list[str] = field(default_factory=list)
    flags: set[str] = field(default_factory=set)  # e.g. "attribute_unknown" for confidence rules


class HopEvaluator(Protocol):
    hop_id: str

    def evaluate(self, ctx: AnalysisContext, inp: HopInput) -> HopOutcome: ...


def onto_path(inp: HopInput, segments: list[Segment]) -> list[Segment]:
    """Map a result computed on eval_ports back onto the path's port range."""
    if inp.eval_ports is None:
        return segments
    return uniform(inp.lo, inp.hi, combine(s.result for s in segments))


def unknown(inp: HopInput, why: str, node: str | None = None) -> HopOutcome:
    return HopOutcome(uniform(inp.lo, inp.hi, HopResult.UNKNOWN), node=node, missing_data=[why])


def single(
    inp: HopInput,
    result: HopResult,
    node: str | None = None,
    evidence: list[dict[str, Any]] | None = None,
) -> HopOutcome:
    return HopOutcome(uniform(inp.lo, inp.hi, result), node=node, evidence=evidence or [])


def api(operation: str, field_path: str, region: str | None) -> dict[str, Any]:
    return {
        "type": "api_field",
        "operation": operation,
        "field_path": field_path,
        "region": region,
        "collected_at": None,
        "rule_id": None,
        "premises": [],
    }


def derivation(rule_id: str, region: str | None, premises: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "type": "derivation",
        "operation": None,
        "field_path": None,
        "region": region,
        "collected_at": None,
        "rule_id": rule_id,
        "premises": premises,
    }
