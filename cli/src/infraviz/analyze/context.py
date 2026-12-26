"""Read-only view of a snapshot for analysis (SPEC §7). Rules and evaluators never mutate it."""

from __future__ import annotations

import ipaddress
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from infraviz.schema.enums import CollectionStatus, Family, RelationshipKind
from infraviz.schema.models import Node, PrefixList, Relationship, Snapshot, Unresolved

Network = ipaddress.IPv4Network | ipaddress.IPv6Network
DEFAULT_EPHEMERAL = (1024, 65535)  # VERIFY: V-019 (SPEC §13-14)
DEFAULT_MAX_PATHS = 5000


def short_id(node_id: str) -> str:
    return node_id.rsplit("/", 1)[-1].rsplit(":", 1)[-1]


def net(value: str | None) -> Network | None:
    if not value:
        return None
    try:
        return ipaddress.ip_network(value, strict=False)
    except ValueError:
        return None


def is_any(value: str | None, family: Family) -> bool:
    """True for the family's /0 — the only range that matches the representative address."""
    n = net(value)
    return n is not None and n.prefixlen == 0 and n.version == (4 if family == Family.IPV4 else 6)


def family_of(n: Network) -> Family:
    return Family.IPV4 if n.version == 4 else Family.IPV6


@dataclass
class Note:
    """Something analysis could not cover; becomes analysis_coverage in Phase 2a-2."""

    region: str | None
    reason: str
    detail: str


@dataclass
class AnalysisContext:
    snap: Snapshot
    ephemeral: tuple[int, int] = DEFAULT_EPHEMERAL
    max_paths: int = DEFAULT_MAX_PATHS
    nodes: dict[str, Node] = field(default_factory=dict)
    out: dict[str, list[Relationship]] = field(default_factory=lambda: defaultdict(list))
    into: dict[str, list[Relationship]] = field(default_factory=lambda: defaultdict(list))
    rels: dict[str, Relationship] = field(default_factory=dict)
    short: dict[tuple[str | None, str], str] = field(default_factory=dict)
    status: dict[tuple[str, str | None, str], CollectionStatus] = field(default_factory=dict)
    prefix_lists: dict[tuple[str, str], PrefixList] = field(default_factory=dict)
    unresolved: dict[str, list[Unresolved]] = field(default_factory=lambda: defaultdict(list))
    notes: list[Note] = field(default_factory=list)

    @classmethod
    def build(cls, snap: Snapshot, **kw: Any) -> AnalysisContext:
        ctx = cls(snap, **kw)
        for n in snap.nodes:
            ctx.nodes[n.id] = n
            ctx.short[(n.region, short_id(n.id))] = n.id
        for r in snap.relationships:
            ctx.rels[r.id] = r
            ctx.out[r.source].append(r)
            ctx.into[r.target].append(r)
        for op in snap.collection.operations:
            ctx.status[(op.service, op.region, op.operation)] = op.status
        for pl in snap.prefix_lists:
            ctx.prefix_lists[(pl.region, pl.id)] = pl
        for u in snap.unresolved:
            ctx.unresolved[u.subject].append(u)
        return ctx

    # ---------------------------------------------------------------- lookups

    def node(self, node_id: str | None) -> Node | None:
        return self.nodes.get(node_id) if node_id else None

    def by_short(self, region: str | None, value: str | None) -> Node | None:
        return self.nodes.get(self.short.get((region, value or ""), ""))

    def targets(self, source: str, kind: RelationshipKind) -> list[Relationship]:
        return sorted((r for r in self.out.get(source, []) if r.kind == kind), key=lambda r: r.id)

    def sources(self, target: str, kind: RelationshipKind) -> list[Relationship]:
        return sorted((r for r in self.into.get(target, []) if r.kind == kind), key=lambda r: r.id)

    def one(self, source: str, kind: RelationshipKind) -> Relationship | None:
        found = self.targets(source, kind)
        return found[0] if found else None

    def missing(self, service: str, region: str | None, operation: str) -> str | None:
        """None when the operation succeeded; otherwise a missing_data sentence."""
        st = self.status.get((service, region, operation))
        if st in (CollectionStatus.SUCCESS, CollectionStatus.NOT_APPLICABLE):
            return None
        return (
            f"{service}:{operation} in {region or 'global'} {st.value if st else 'not collected'}"
        )
