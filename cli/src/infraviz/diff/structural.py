"""Structural snapshot diff (SPEC §8.8): seven change classes, volatile split, replacement
candidates, 1-hop impact. Path-level impact analysis (blast radius) is Phase 3."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from typing import Any

from infraviz.diff.volatile import split_volatile
from infraviz.redact import check_diff_compatible
from infraviz.schema.diff import (
    Change,
    ChangeClass,
    ReplacementCandidate,
    SnapshotDiff,
    SnapshotRef,
)

RULE_FIELDS: dict[str, tuple[str, ...]] = {
    "security_group": ("ingress", "egress"),
    "network_acl": ("entries",),
    "route_table": ("routes",),
}
TRAFFIC_KINDS = {"route", "listener_forwards", "targets", "service_registers"}


def _ref(doc: dict[str, Any]) -> SnapshotRef:
    meta = doc["metadata"]
    red = meta.get("redaction", {})
    return SnapshotRef(
        account_id=meta["account_id"],
        generated_at=meta["generated_at"],
        schema_version=doc["schema_version"],
        redaction_level=red.get("level", "none"),
        salt_fingerprint=red.get("salt_fingerprint"),
        node_count=len(doc.get("nodes", [])),
        relationship_count=len(doc.get("relationships", [])),
    )


def _cid(*parts: object) -> str:
    raw = json.dumps(parts, sort_keys=True, default=str, separators=(",", ":"))
    return "change:" + hashlib.sha256(raw.encode()).hexdigest()[:16]


def _canon(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


class _Graph:
    def __init__(self, doc: dict[str, Any]) -> None:
        self.nodes: dict[str, dict[str, Any]] = {n["id"]: n for n in doc.get("nodes", [])}
        self.rels: dict[str, dict[str, Any]] = {r["id"]: r for r in doc.get("relationships", [])}
        self.findings: dict[str, dict[str, Any]] = {f["id"]: f for f in doc.get("findings", [])}
        self.paths: dict[str, dict[str, Any]] = {p["id"]: p for p in doc.get("paths", [])}
        self.children: dict[str, list[str]] = defaultdict(list)
        for n in self.nodes.values():
            if n["containment"]["parent"]:
                self.children[n["containment"]["parent"]].append(n["id"])
        self.into: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in self.rels.values():
            self.into[r["target"]].append(r)

    def name(self, node_id: str) -> str:
        return str(self.nodes[node_id]["name"]) if node_id in self.nodes else node_id

    def impact(self, node_id: str) -> set[str]:
        """1-hop impact: SG -> its holders; NACL or route table -> associated subnets and
        what is inside them."""
        node = self.nodes.get(node_id)
        if node is None:
            return set()
        out: set[str] = set()
        if node["type"] == "security_group":
            out |= {r["source"] for r in self.into[node_id] if r["kind"] == "uses_security_group"}
        elif node["type"] in ("network_acl", "route_table"):
            kind = "subnet_network_acl" if node["type"] == "network_acl" else "subnet_route_table"
            for r in self.into[node_id]:
                if r["kind"] == kind:
                    out.add(r["source"])
                    out |= set(self.children.get(r["source"], []))
        return out


def _rule_diff(before: list[Any], after: list[Any]) -> tuple[list[Any], list[Any]]:
    b = {_canon(x): x for x in before}
    a = {_canon(x): x for x in after}
    return [a[k] for k in sorted(a.keys() - b.keys())], [b[k] for k in sorted(b.keys() - a.keys())]


def diff(old_doc: dict[str, Any], new_doc: dict[str, Any]) -> SnapshotDiff:
    check_diff_compatible(old_doc, new_doc)
    old, new = _Graph(old_doc), _Graph(new_doc)
    changes: list[Change] = []
    volatile: list[Change] = []

    _exposure(old, new, changes)

    added = sorted(new.nodes.keys() - old.nodes.keys())
    removed = sorted(old.nodes.keys() - new.nodes.keys())
    for nid in added:
        n = new.nodes[nid]
        changes.append(
            Change(
                id=_cid("added", nid),
                classification=ChangeClass.RESOURCE_ADDED,
                subject=nid,
                node_type=n["type"],
                summary=f"{n['type'].replace('_', ' ')} {n['name']} added",
                after=n,
            )
        )
    for nid in removed:
        n = old.nodes[nid]
        changes.append(
            Change(
                id=_cid("removed", nid),
                classification=ChangeClass.RESOURCE_REMOVED,
                subject=nid,
                node_type=n["type"],
                summary=f"{n['type'].replace('_', ' ')} {n['name']} removed",
                before=n,
            )
        )

    for nid in sorted(old.nodes.keys() & new.nodes.keys()):
        _node_changes(old, new, nid, changes, volatile)

    for rid in sorted(old.rels.keys() ^ new.rels.keys()):
        is_new = rid in new.rels
        rel = (new if is_new else old).rels[rid]
        graph = new if is_new else old
        cls = (
            ChangeClass.TRAFFIC_CHANGED
            if rel["kind"] in TRAFFIC_KINDS
            else ChangeClass.ATTACHMENT_CHANGED
        )
        verb = "added" if is_new else "removed"
        impact = {rel["source"], rel["target"]} if cls == ChangeClass.ATTACHMENT_CHANGED else set()
        changes.append(
            Change(
                id=_cid(verb, rid),
                classification=cls,
                subject=rid,
                summary=(
                    f"{rel['kind'].replace('_', ' ')} {graph.name(rel['source'])} -> "
                    f"{graph.name(rel['target'])} {verb}"
                ),
                before=None if is_new else rel,
                after=rel if is_new else None,
                impact=sorted(i for i in impact if i in new.nodes or i in old.nodes),
            )
        )

    order = list(ChangeClass)
    changes.sort(key=lambda c: (order.index(c.classification), c.subject, c.id))
    volatile.sort(key=lambda c: (c.subject, c.id))
    return SnapshotDiff(
        old=_ref(old_doc),
        new=_ref(new_doc),
        changes=changes,
        volatile_changes=volatile,
        replacement_candidates=_replacements(old, new, removed, added),
    )


def _exposure(old: _Graph, new: _Graph, changes: list[Change]) -> None:
    def key(f: dict[str, Any]) -> str:
        return _canon([f["rule_id"], sorted(f["resource_ids"]), f.get("path_id")])

    old_by_key = {key(f): f for f in old.findings.values()}
    new_by_key = {key(f): f for f in new.findings.values()}
    for k in sorted(old_by_key.keys() | new_by_key.keys()):
        before, after = old_by_key.get(k), new_by_key.get(k)
        if before and after and before["category"] == after["category"]:
            continue
        f = after or before
        assert f is not None
        if before and after:
            summary = (
                f"{f['rule_id']}: {before['category'].replace('_', ' ')} -> "
                f"{after['category'].replace('_', ' ')}: {f['title']}"
            )
        elif after:
            summary = f"{f['rule_id']} new: {f['title']}"
        else:
            summary = f"{f['rule_id']} resolved: {f['title']}"
        changes.append(
            Change(
                id=_cid("finding", k),
                classification=ChangeClass.EXPOSURE_CHANGE,
                subject=f["id"],
                summary=summary,
                before=before,
                after=after,
                impact=sorted(f["resource_ids"]),
            )
        )
    for pid in sorted(old.paths.keys() | new.paths.keys()):
        before, after = old.paths.get(pid), new.paths.get(pid)
        if before and after and before["verdict"] == after["verdict"]:
            continue
        p = after or before
        assert p is not None
        dest = p["destination"].get("node") or ""
        was = before["verdict"] if before else "none"
        now = after["verdict"] if after else "none"
        first = p["segments"][0]["port_range"][0] if p.get("segments") else ""
        where = ", ".join(
            str(x) for x in (f"{p['protocol'].upper()} {first}", p.get("via", {}).get("az")) if x
        )
        changes.append(
            Change(
                id=_cid("path", pid),
                classification=ChangeClass.EXPOSURE_CHANGE,
                subject=pid,
                summary=f"path to {(new if after else old).name(dest)} ({where}): {was} -> {now}",
                before=was,
                after=now,
                impact=[dest] if dest else [],
            )
        )


def _node_changes(
    old: _Graph, new: _Graph, nid: str, changes: list[Change], volatile: list[Change]
) -> None:
    a, b = old.nodes[nid], new.nodes[nid]
    ntype = b["type"]
    if a["containment"]["parent"] != b["containment"]["parent"]:
        changes.append(
            Change(
                id=_cid("moved", nid),
                classification=ChangeClass.CONTAINMENT_CHANGED,
                subject=nid,
                node_type=ntype,
                summary=(
                    f"{b['name']} moved from {old.name(a['containment']['parent'] or '')} to "
                    f"{new.name(b['containment']['parent'] or '')}"
                ),
                before=a["containment"]["parent"],
                after=b["containment"]["parent"],
            )
        )
    props_a, vol_a = split_volatile(ntype, dict(a.get("properties", {})))
    props_b, vol_b = split_volatile(ntype, dict(b.get("properties", {})))
    for field in RULE_FIELDS.get(ntype, ()):
        added_rules, removed_rules = _rule_diff(
            props_a.pop(field, []) or [], props_b.pop(field, []) or []
        )
        if added_rules or removed_rules:
            impact = old.impact(nid) | new.impact(nid)
            changes.append(
                Change(
                    id=_cid("rules", nid, field),
                    classification=ChangeClass.RULE_CHANGED,
                    subject=nid,
                    node_type=ntype,
                    summary=(
                        f"{b['name']} {field}: {len(added_rules)} added, "
                        f"{len(removed_rules)} removed"
                    ),
                    before=removed_rules,
                    after=added_rules,
                    impact=sorted(impact),
                )
            )
    stable_a = {"name": a["name"], "tags": a.get("tags", {}), **props_a}
    stable_b = {"name": b["name"], "tags": b.get("tags", {}), **props_b}
    changed = sorted(
        k
        for k in stable_a.keys() | stable_b.keys()
        if _canon(stable_a.get(k)) != _canon(stable_b.get(k))
    )
    if changed:
        changes.append(
            Change(
                id=_cid("props", nid),
                classification=ChangeClass.PROPERTY_CHANGED,
                subject=nid,
                node_type=ntype,
                summary=f"{b['name']}: {', '.join(changed)} changed",
                before={k: stable_a.get(k) for k in changed},
                after={k: stable_b.get(k) for k in changed},
            )
        )
    vchanged = sorted(
        k for k in vol_a.keys() | vol_b.keys() if _canon(vol_a.get(k)) != _canon(vol_b.get(k))
    )
    if vchanged:
        volatile.append(
            Change(
                id=_cid("volatile", nid),
                classification=ChangeClass.PROPERTY_CHANGED,
                subject=nid,
                node_type=ntype,
                summary=f"{b['name']}: {', '.join(vchanged)} changed",
                before={k: vol_a.get(k) for k in vchanged},
                after={k: vol_b.get(k) for k in vchanged},
                volatile=True,
            )
        )


def _replacements(
    old: _Graph, new: _Graph, removed: list[str], added: list[str]
) -> list[ReplacementCandidate]:
    def key(g: _Graph, nid: str) -> tuple[str, str, str] | None:
        n = g.nodes[nid]
        name_tag = n.get("tags", {}).get("Name")
        if not name_tag:
            return None
        return n["type"], name_tag, n["containment"]["parent"] or ""

    pool: dict[tuple[str, str, str], list[str]] = defaultdict(list)
    for nid in added:
        k = key(new, nid)
        if k:
            pool[k].append(nid)
    out = []
    for nid in removed:
        k = key(old, nid)
        if k and pool.get(k):
            out.append(
                ReplacementCandidate(removed=nid, added=pool[k].pop(0), node_type=k[0], name=k[1])
            )
    return out
