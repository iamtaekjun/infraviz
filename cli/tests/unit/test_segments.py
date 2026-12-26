"""Property-based tests for port segment arithmetic (SPEC §7.3, Phase 2a-1 DoD)."""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from infraviz.analyze.segments import (
    MAX_SEGMENTS,
    Segment,
    cap,
    combine,
    compose,
    from_intervals,
    merge,
    result_at,
    verdict,
)
from infraviz.schema.enums import HopResult as H
from infraviz.schema.enums import PathVerdict as V

RESULTS = st.sampled_from([H.PASS, H.FAIL, H.UNKNOWN, H.NOT_APPLICABLE])
LO, HI = 0, 2000


@st.composite
def partition(draw: st.DrawFn, lo: int = LO, hi: int = HI) -> list[Segment]:
    """Random segments covering [lo, hi] exactly."""
    cuts = sorted(set(draw(st.lists(st.integers(lo + 1, hi), max_size=12))))
    points = [lo, *cuts, hi + 1]
    return [Segment(a, b - 1, draw(RESULTS)) for a, b in zip(points, points[1:], strict=False)]


def covers_exactly(segs: list[Segment], lo: int, hi: int) -> bool:
    return (
        segs[0].lo == lo
        and segs[-1].hi == hi
        and all(a.hi + 1 == b.lo for a, b in zip(segs, segs[1:], strict=False))
    )


@settings(max_examples=300)
@given(st.lists(partition(), min_size=1, max_size=5), st.integers(LO, HI), st.integers(LO, HI))
def test_compose_matches_per_port_rule(hops: list[list[Segment]], a: int, b: int) -> None:
    lo, hi = min(a, b), max(a, b)
    out = compose(lo, hi, hops)
    assert covers_exactly(out, lo, hi)
    for port in {lo, hi, (lo + hi) // 2, *[s.lo for h in hops for s in h if lo <= s.lo <= hi]}:
        expected = combine(result_at(h, port) for h in hops)
        assert result_at(out, port) == expected
    assert all(x.result != y.result for x, y in zip(out, out[1:], strict=False))  # merged


def test_combine_precedence() -> None:
    assert combine([H.PASS, H.NOT_APPLICABLE]) == H.PASS
    assert combine([H.PASS, H.UNKNOWN]) == H.UNKNOWN
    assert combine([H.UNKNOWN, H.FAIL, H.PASS]) == H.FAIL
    assert combine([]) == H.PASS


def test_gap_in_a_hop_is_unknown() -> None:
    out = compose(0, 10, [[Segment(0, 4, H.PASS)]])
    assert out == [Segment(0, 4, H.PASS), Segment(5, 10, H.UNKNOWN)]


@given(st.lists(st.tuples(st.integers(LO, HI), st.integers(LO, HI)), max_size=8))
def test_from_intervals_marks_allowed_ports(raw: list[tuple[int, int]]) -> None:
    allowed = [(min(a, b), max(a, b)) for a, b in raw]
    out = from_intervals(LO, HI, allowed)
    assert covers_exactly(out, LO, HI)
    for port in {LO, HI, *[x for iv in allowed for x in iv]}:
        inside = any(a <= port <= b for a, b in allowed)
        assert result_at(out, port) == (H.PASS if inside else H.FAIL)


@given(st.integers(1, 200))
def test_cap_limits_segments(n: int) -> None:
    segs = [Segment(i * 2, i * 2 + 1, H.PASS if i % 2 else H.FAIL) for i in range(n)]
    out, capped = cap(segs)
    assert len(out) <= MAX_SEGMENTS
    assert capped == (n > MAX_SEGMENTS)
    assert out[0].lo == 0 and out[-1].hi == segs[-1].hi
    if capped:
        assert out[-1].result == H.UNKNOWN and out[-1].lo == segs[MAX_SEGMENTS - 1].lo


def test_verdicts() -> None:
    p, f, u = H.PASS, H.FAIL, H.UNKNOWN
    assert verdict([Segment(0, 1, p)]) == V.REACHABLE_BY_CONFIG
    assert verdict([Segment(0, 1, p), Segment(2, 3, f)]) == V.PARTIALLY_REACHABLE
    assert verdict([Segment(0, 1, p), Segment(2, 3, u)]) == V.PARTIALLY_REACHABLE
    assert verdict([Segment(0, 1, u), Segment(2, 3, f)]) == V.INDETERMINATE
    assert verdict([Segment(0, 1, f)]) == V.BLOCKED
    assert merge([Segment(2, 3, p), Segment(0, 1, p)]) == [Segment(0, 3, p)]
