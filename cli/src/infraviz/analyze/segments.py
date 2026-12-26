"""Port segment arithmetic (SPEC §7.3).

A hop answers "for which ports of the path's range does this hop pass, fail, or stay unknown".
The path result is the per-port composition of every hop: any fail -> fail, otherwise any
unknown -> unknown, otherwise pass (not_applicable counts as pass).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from infraviz.schema.enums import HopResult, PathVerdict

MAX_SEGMENTS = 64
PORT_MIN, PORT_MAX = 0, 65535


@dataclass(frozen=True, order=True)
class Segment:
    lo: int
    hi: int
    result: HopResult


_RANK = {HopResult.PASS: 0, HopResult.NOT_APPLICABLE: 0, HopResult.UNKNOWN: 1, HopResult.FAIL: 2}


def combine(results: Iterable[HopResult]) -> HopResult:
    worst = HopResult.PASS
    for r in results:
        if _RANK[r] > _RANK[worst]:
            worst = HopResult.FAIL if r == HopResult.FAIL else HopResult.UNKNOWN
    return worst


def uniform(lo: int, hi: int, result: HopResult) -> list[Segment]:
    return [Segment(lo, hi, result)]


def merge(segments: Sequence[Segment]) -> list[Segment]:
    """Sort and merge adjacent segments with the same result."""
    out: list[Segment] = []
    for s in sorted(segments):
        if out and out[-1].result == s.result and out[-1].hi + 1 == s.lo:
            out[-1] = Segment(out[-1].lo, s.hi, s.result)
        else:
            out.append(s)
    return out


def result_at(segments: Sequence[Segment], port: int) -> HopResult:
    for s in segments:
        if s.lo <= port <= s.hi:
            return s.result
    return HopResult.UNKNOWN  # a hop that says nothing about a port cannot pass it


def compose(lo: int, hi: int, hops: Sequence[Sequence[Segment]]) -> list[Segment]:
    """Per-port composition over [lo, hi]. Gaps inside a hop count as unknown."""
    cuts = {lo, hi + 1}
    for segs in hops:
        for s in segs:
            for edge in (s.lo, s.hi + 1):
                if lo <= edge <= hi + 1:
                    cuts.add(edge)
    points = sorted(cuts)
    out = [
        Segment(a, b - 1, combine(result_at(segs, a) for segs in hops) if hops else HopResult.PASS)
        for a, b in zip(points, points[1:], strict=False)
    ]
    return merge(out)


def from_intervals(
    lo: int,
    hi: int,
    allowed: Iterable[tuple[int, int]],
    unknown: Iterable[tuple[int, int]] = (),
    otherwise: HopResult = HopResult.FAIL,
) -> list[Segment]:
    """Segments over [lo, hi]: pass on `allowed`, unknown on `unknown` (if not allowed),
    `otherwise` elsewhere."""
    layers = [
        [
            Segment(max(a, lo), min(b, hi), HopResult.PASS)
            for a, b in allowed
            if a <= hi and b >= lo
        ],
        [
            Segment(max(a, lo), min(b, hi), HopResult.UNKNOWN)
            for a, b in unknown
            if a <= hi and b >= lo
        ],
    ]
    cuts = {lo, hi + 1}
    for layer in layers:
        for s in layer:
            cuts |= {s.lo, s.hi + 1}
    points = sorted(cuts)
    out = []
    for a, b in zip(points, points[1:], strict=False):
        if any(s.lo <= a <= s.hi for s in layers[0]):
            r = HopResult.PASS
        elif any(s.lo <= a <= s.hi for s in layers[1]):
            r = HopResult.UNKNOWN
        else:
            r = otherwise
        out.append(Segment(a, b - 1, r))
    return merge(out)


def cap(segments: Sequence[Segment], limit: int = MAX_SEGMENTS) -> tuple[list[Segment], bool]:
    """At most `limit` segments; the excess becomes one unknown segment (SPEC §7.3)."""
    if len(segments) <= limit:
        return list(segments), False
    head = list(segments[: limit - 1])
    tail = segments[limit - 1 :]
    return head + [Segment(tail[0].lo, tail[-1].hi, HopResult.UNKNOWN)], True


def verdict(segments: Sequence[Segment]) -> PathVerdict:
    results = {s.result for s in segments}
    passing = results & {HopResult.PASS, HopResult.NOT_APPLICABLE}
    if passing and results <= {HopResult.PASS, HopResult.NOT_APPLICABLE}:
        return PathVerdict.REACHABLE_BY_CONFIG
    if passing:
        return PathVerdict.PARTIALLY_REACHABLE
    if HopResult.UNKNOWN in results:
        return PathVerdict.INDETERMINATE
    return PathVerdict.BLOCKED


def union(intervals: Iterable[tuple[int, int]]) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    for a, b in sorted(intervals):
        if out and a <= out[-1][1] + 1:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out
