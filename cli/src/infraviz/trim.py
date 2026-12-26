"""`infraviz trim` (SPEC §5.4): cut a snapshot down to some VPCs for sharing.

Nodes outside the scope are removed. Nodes outside the scope that something inside still refers
to stay as `out_of_scope: true` stubs without children. A stub's containment parent may be
missing from the trimmed snapshot (docs/QUESTIONS.md Q-018). Analysis results in a trimmed
snapshot were computed before trimming.
"""

from __future__ import annotations

import copy
from typing import Any

from infraviz.schema.enums import NodeType

ANCESTOR_TYPES = {NodeType.ACCOUNT.value, NodeType.REGION.value}


class TrimError(ValueError):
    pass


def trim(doc: dict[str, Any], vpc_ids: list[str]) -> dict[str, Any]:
    out = copy.deepcopy(doc)
    nodes = {n["id"]: n for n in out.get("nodes", [])}
    roots = {
        nid for nid, n in nodes.items() if n["type"] == "vpc" and nid.rsplit("/", 1)[-1] in vpc_ids
    }
    missing = sorted(set(vpc_ids) - {r.rsplit("/", 1)[-1] for r in roots})
    if missing:
        raise TrimError(f"VPC not in snapshot: {', '.join(missing)}")

    def chain(nid: str) -> list[str]:
        out_: list[str] = []
        cur: str | None = nid
        while cur and cur in nodes and cur not in out_:
            out_.append(cur)
            cur = nodes[cur]["containment"]["parent"]
        return out_

    keep = {nid for nid in nodes if roots & set(chain(nid))}
    # Account and region containers of kept VPCs stay as real nodes.
    keep |= {a for nid in roots for a in chain(nid) if nodes[a]["type"] in ANCESTOR_TYPES}

    rels = [r for r in out.get("relationships", []) if r["source"] in keep or r["target"] in keep]
    referenced: set[str] = set()
    for r in rels:
        referenced |= {r["source"], r["target"]}
        for ev in r["evidence"]:
            referenced |= {
                p["id"] for p in ev.get("premises", []) if p["ref_type"] == "node_property"
            }
    for nid in keep:
        for ev in nodes[nid]["containment"].get("evidence", []):
            referenced |= {
                p["id"] for p in ev.get("premises", []) if p["ref_type"] == "node_property"
            }
    unresolved = [u for u in out.get("unresolved", []) if u["subject"] in keep]
    for u in unresolved:
        referenced |= set(u.get("candidates", []))
    paths = [p for p in out.get("paths", []) if p["destination"].get("node") in keep]
    for p in paths:
        referenced |= {h["node"] for h in p.get("hops", []) if h.get("node")}
        referenced |= {p["source"].get("node")} - {None}
    findings = [f for f in out.get("findings", []) if set(f["resource_ids"]) & keep]
    for f in findings:
        referenced |= set(f["resource_ids"])
    kept_path_ids = {p["id"] for p in paths}
    for f in findings:
        if f.get("path_id") and f["path_id"] not in kept_path_ids:
            f["path_id"] = None

    stubs = (referenced & set(nodes)) - keep
    kept_rel_ids = {r["id"] for r in rels}
    # Premises may point at relationships that were dropped; keep those too.
    for r in list(rels):
        for ev in r["evidence"]:
            for p in ev.get("premises", []):
                if p["ref_type"] == "relationship" and p["id"] not in kept_rel_ids:
                    extra = next((x for x in out["relationships"] if x["id"] == p["id"]), None)
                    if extra is not None:
                        rels.append(extra)
                        kept_rel_ids.add(extra["id"])
                        stubs |= {extra["source"], extra["target"]} - keep

    new_nodes = []
    for nid, n in nodes.items():
        if nid in keep:
            new_nodes.append(n)
        elif nid in stubs:
            stub = dict(n)
            stub["out_of_scope"] = True
            new_nodes.append(stub)
    out["nodes"] = new_nodes
    out["relationships"] = rels
    out["unresolved"] = unresolved
    out["paths"] = paths
    out["findings"] = findings
    pl_refs = _prefix_list_refs(new_nodes)
    out["prefix_lists"] = [p for p in out.get("prefix_lists", []) if p["id"] in pl_refs]

    scope = out["metadata"].setdefault("scope", {})
    scope["trimmed"] = True
    scope.setdefault("default_view", {})["vpc_ids"] = sorted(vpc_ids)
    return out


def _prefix_list_refs(nodes: list[dict[str, Any]]) -> set[str]:
    refs: set[str] = set()
    for n in nodes:
        props = n.get("properties", {})
        for rule in props.get("ingress", []) + props.get("egress", []):
            refs |= {s["value"] for s in rule.get("sources", []) if s["kind"] == "prefix_list"}
        refs |= {r["destination"] for r in props.get("routes", []) if r["family"] == "prefix_list"}
    return refs
