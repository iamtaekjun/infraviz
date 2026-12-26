"""Path assembly and verdicts (SPEC §7.3, §7.7)."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any, Protocol

from infraviz.analyze.context import AnalysisContext
from infraviz.analyze.hops import EVALUATORS
from infraviz.analyze.hops.base import HopInput, HopOutcome
from infraviz.analyze.segments import cap, compose, verdict
from infraviz.schema.enums import Family, HopResult, PathType
from infraviz.schema.enums import Protocol as Proto


@dataclass
class Step:
    hop: str  # name in the path (e.g. "target_nacl_inbound")
    run: Callable[[AnalysisContext], HopOutcome]
    stop_on_fail: bool = False  # e.g. rds_public_endpoint: a private endpoint ends the path


def step(hop: str, inp: HopInput, evaluator: str | None = None, stop_on_fail: bool = False) -> Step:
    ev = EVALUATORS[evaluator or inp.hop_id]
    return Step(hop, lambda ctx: ev.evaluate(ctx, inp), stop_on_fail)


@dataclass
class PathCandidate:
    planner: str
    family: Family
    protocol: Proto
    lo: int
    hi: int
    destination: str
    steps: list[Step]
    key: tuple[Any, ...]  # extra identity (ENI, AZ, listener, rule, target ...)
    via: dict[str, Any] = field(default_factory=dict)
    attributes: dict[str, Any] = field(default_factory=dict)
    backend: bool = False  # LB backend paths are reduced first under --max-paths


class PathPlanner(Protocol):
    path_type: PathType
    planner_id: str

    def candidates(self, ctx: AnalysisContext) -> Iterable[PathCandidate]: ...


def path_id(c: PathCandidate) -> str:
    raw = json.dumps(
        [c.planner, c.family.value, c.protocol.value, c.lo, c.hi, c.destination, list(c.key)],
        separators=(",", ":"),
        default=str,
    )
    return f"path:{PathType.INTERNET_INBOUND.value}:{hashlib.sha256(raw.encode()).hexdigest()[:16]}"


def run_steps(ctx: AnalysisContext, steps: list[Step]) -> list[tuple[str, HopOutcome]]:
    out = []
    for s in steps:
        outcome = s.run(ctx)
        out.append((s.hop, outcome))
        if s.stop_on_fail and all(seg.result == HopResult.FAIL for seg in outcome.segments):
            break
    return out


def build_path(ctx: AnalysisContext, c: PathCandidate) -> dict[str, Any]:
    results = run_steps(ctx, c.steps)
    segments, capped = cap(compose(c.lo, c.hi, [o.segments for _, o in results]))
    hops: list[dict[str, Any]] = []
    restricted: set[str] = set(c.attributes.get("restricted_sources", []))
    for seq, (name, o) in enumerate(results, start=1):
        restricted |= set(o.restricted_sources)
        hops.append(
            {
                "seq": seq,
                "hop": name,
                "node": o.node,
                "segments": [
                    {"port_range": [s.lo, s.hi], "result": s.result.value} for s in o.segments
                ],
                "evidence": o.evidence,
                "missing_data": sorted(set(o.missing_data)),
                "partial_ranges": o.partial_ranges,
                "candidates": o.candidates,
            }
        )
    if capped and hops:
        hops[0]["missing_data"].append("segment limit exceeded")
    attributes = {
        "requires_authentication": False,
        "terminates_at_listener": False,
        "failover_verdict": None,
        **c.attributes,
        "restricted_sources": sorted(restricted),
    }
    return {
        "id": path_id(c),
        "path_type": PathType.INTERNET_INBOUND.value,
        "planner": c.planner,
        "source": {"kind": "internet", "family": c.family.value},
        "destination": {"kind": "node", "node": c.destination},
        "protocol": c.protocol.value,
        "segments": [{"port_range": [s.lo, s.hi], "verdict": s.result.value} for s in segments],
        "via": c.via,
        "hops": hops,
        "attributes": attributes,
        "verdict": verdict(segments).value,
    }


def path_verdict(ctx: AnalysisContext, c: PathCandidate) -> str:
    results = run_steps(ctx, c.steps)
    return verdict(compose(c.lo, c.hi, [o.segments for _, o in results])).value
