"""Referential integrity checks (SPEC §4.11).

Errors make `validate` fail (exit 1). Warnings are listed but do not fail.
The Viewer re-implements errors 1-3 only, using `schema/topology.json`.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from infraviz.schema.enums import (
    Certainty,
    CollectionStatus,
    EvidenceType,
    PremiseRefType,
    RedactionLevel,
)
from infraviz.schema.models import ALLOWED_FINDING_COMBINATIONS, Snapshot
from infraviz.schema.topology import ALLOWED_PARENTS, RELATIONSHIP_RULES


@dataclass
class IntegrityReport:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def _duplicates(ids: list[str]) -> list[str]:
    return sorted(i for i, n in Counter(ids).items() if n > 1)


def check_integrity(snap: Snapshot) -> IntegrityReport:
    r = IntegrityReport()
    nodes = {n.id: n for n in snap.nodes}
    rels = {rel.id: rel for rel in snap.relationships}

    # 1. unique ids
    for label, ids in (
        ("node", [n.id for n in snap.nodes]),
        ("relationship", [x.id for x in snap.relationships]),
        ("path", [p.id for p in snap.paths]),
        ("finding", [f.id for f in snap.findings]),
    ):
        for dup in _duplicates(ids):
            r.errors.append(f"E1 duplicate {label} id: {dup}")

    # 2. containment parent exists, allowed type, no cycles
    for n in snap.nodes:
        parent_id = n.containment.parent
        allowed = ALLOWED_PARENTS[n.type]
        if parent_id is None:
            if None not in allowed:
                r.errors.append(f"E2 node {n.id} ({n.type}) has no parent")
            continue
        parent = nodes.get(parent_id)
        if parent is None:
            # A trim stub may keep a pointer to a container that was cut away (Q-018).
            if not n.out_of_scope:
                r.errors.append(f"E2 node {n.id} parent not found: {parent_id}")
        elif parent.type not in allowed:
            r.errors.append(f"E2 node {n.id} ({n.type}) parent type {parent.type} not allowed")
    for n in snap.nodes:
        seen: set[str] = set()
        cur: str | None = n.id
        while cur is not None and cur in nodes:
            if cur in seen:
                r.errors.append(f"E2 containment cycle at {n.id}")
                break
            seen.add(cur)
            cur = nodes[cur].containment.parent

    # 3. relationship endpoints exist and (kind, source type, target type) is allowed
    for rel in snap.relationships:
        src, tgt = nodes.get(rel.source), nodes.get(rel.target)
        if src is None or tgt is None:
            r.errors.append(f"E3 relationship {rel.id} dangling endpoint")
            continue
        category, src_types, tgt_types = RELATIONSHIP_RULES[rel.kind]
        if rel.category != category:
            r.errors.append(f"E3 relationship {rel.id} kind {rel.kind} must be {category}")
        if src.type not in src_types or tgt.type not in tgt_types:
            r.errors.append(
                f"E3 relationship {rel.id} {rel.kind} not allowed for {src.type} -> {tgt.type}"
            )

    # 4. derived evidence premises exist
    def check_evidence(owner: str, evidence_list: list[object]) -> None:
        for ev in evidence_list:
            if getattr(ev, "type", None) != EvidenceType.DERIVATION:
                continue
            if not getattr(ev, "rule_id", None) or not getattr(ev, "premises", None):
                r.errors.append(f"E4 {owner} derivation evidence needs rule_id and premises")
            for prem in getattr(ev, "premises", []):
                target = rels if prem.ref_type == PremiseRefType.RELATIONSHIP else nodes
                if prem.id not in target:
                    r.errors.append(f"E4 {owner} premise not found: {prem.id}")

    for n in snap.nodes:
        check_evidence(f"node {n.id}", list(n.containment.evidence))
    for rel in snap.relationships:
        check_evidence(f"relationship {rel.id}", list(rel.evidence))
    # derived certainty must be backed by a derivation (SPEC §4.4)
    owners = [(f"node {n.id}", n.containment.certainty, n.containment.evidence) for n in snap.nodes]
    owners += [(f"relationship {x.id}", x.certainty, x.evidence) for x in snap.relationships]
    for owner, certainty, evidence in owners:
        if certainty == Certainty.DERIVED and not any(
            e.type == EvidenceType.DERIVATION for e in evidence
        ):
            r.errors.append(f"E4 {owner} is derived without derivation evidence")

    # 5. unresolved subject/candidates exist
    for u in snap.unresolved:
        if u.subject not in nodes:
            r.errors.append(f"E5 unresolved {u.id} subject not found: {u.subject}")
        for c in u.candidates:
            if c not in nodes:
                r.errors.append(f"E5 unresolved {u.id} candidate not found: {c}")

    # 6. path / finding references exist
    path_ids = {p.id for p in snap.paths}
    for p in snap.paths:
        for ep in (p.source, p.destination):
            if ep.node is not None and ep.node not in nodes:
                r.errors.append(f"E6 path {p.id} endpoint not found: {ep.node}")
        for hop in p.hops:
            if hop.node is not None and hop.node not in nodes:
                r.errors.append(f"E6 path {p.id} hop {hop.seq} node not found: {hop.node}")
    for f in snap.findings:
        for rid in f.resource_ids:
            if rid not in nodes:
                r.errors.append(f"E6 finding {f.id} resource not found: {rid}")
        if f.path_id is not None and f.path_id not in path_ids:
            r.errors.append(f"E6 finding {f.id} path not found: {f.path_id}")

    # 7. out_of_scope stubs only in trimmed snapshots, and without children
    parents_in_use = {n.containment.parent for n in snap.nodes}
    for n in snap.nodes:
        if not n.out_of_scope:
            continue
        if not snap.metadata.scope.trimmed:
            r.errors.append(f"E7 out_of_scope node {n.id} in untrimmed snapshot")
        if n.id in parents_in_use:
            r.errors.append(f"E7 out_of_scope node {n.id} has children")

    # 8. redaction fingerprint presence
    red = snap.metadata.redaction
    if red.level == RedactionLevel.NONE and red.salt_fingerprint is not None:
        r.errors.append("E8 redaction level none must not have salt_fingerprint")
    if red.level != RedactionLevel.NONE and not red.salt_fingerprint:
        r.errors.append(f"E8 redaction level {red.level} requires salt_fingerprint")

    # 9. finding (category, exposure_type) combination
    for f in snap.findings:
        if (f.category, f.exposure_type) not in ALLOWED_FINDING_COMBINATIONS:
            r.errors.append(
                f"E9 finding {f.id} combination not allowed: {f.category} x {f.exposure_type}"
            )

    # warnings
    short_ids = {i.rsplit("/", 1)[-1].rsplit(":", 1)[-1] for i in nodes}
    for n in snap.nodes:
        props = n.properties.model_dump()
        for key in ("security_group_ids", "subnet_ids", "eni_ids", "vpc_subnet_ids"):
            for ref in props.get(key, []) or []:
                if ref not in short_ids and ref not in nodes:
                    r.warnings.append(f"W1 node {n.id} {key} references uncollected {ref}")
    present_types = {n.type for n in snap.nodes}
    for s in snap.collection.summary:
        if s.status == CollectionStatus.FAILED and not (set(s.affected_node_types) & present_types):
            r.warnings.append(f"W2 {s.service}/{s.region} failed; no dependent nodes present")

    return r
