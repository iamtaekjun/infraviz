// Read-only helpers over analysed paths (SPEC §8.7). The viewer never computes paths.
import type { Path, Snapshot } from "../types/snapshot";
import type { SnapshotIndex } from "./model";

export const HOP_LABEL: Record<string, string> = {
  public_address: "Public address",
  route_to_internet: "Route to internet",
  nacl_inbound: "Network ACL, inbound",
  nacl_return: "Network ACL, return traffic",
  security_group: "Security group",
  lb_public_node: "Load balancer public node",
  listener: "Listener",
  listener_rule_condition: "Listener rule conditions",
  weighted_forward: "Weighted forward",
  target_resolution: "Target",
  target_nacl_inbound: "Target network ACL, inbound",
  target_nacl_return: "Target network ACL, return traffic",
  target_security_group: "Target security group",
  rds_public_endpoint: "Public endpoint",
};

export const VERDICT_LABEL: Record<string, string> = {
  reachable_by_config: "Reachable by configuration",
  partially_reachable: "Partly reachable",
  indeterminate: "Cannot be determined",
  blocked: "Blocked",
};

export function pathIndex(snap: Snapshot): Map<string, Path> {
  return new Map((snap.paths ?? []).map((p) => [p.id, p]));
}

export function ports(p: Path): string {
  const segs = p.segments ?? [];
  if (!segs.length) return "";
  const lo = segs[0].port_range[0];
  const hi = segs[segs.length - 1].port_range[1];
  return lo === hi ? String(lo) : `${lo}–${hi}`;
}

export function family(p: Path): string {
  return p.source.family === "ipv6" ? "IPv6" : "IPv4";
}

/** Paths that differ from `p` only by availability zone (LB comparison tabs, §8.7). */
export function azSiblings(snap: Snapshot, p: Path): Path[] {
  if (p.planner !== "lb_inbound") return [p];
  const key = (x: Path) =>
    [
      x.planner,
      x.source.family,
      x.protocol,
      x.destination.node,
      x.via?.listener,
      x.via?.rule_priority ?? "",
      x.via?.action_order ?? "",
      x.via?.target_group ?? "",
    ].join("|");
  const k = key(p);
  return (snap.paths ?? [])
    .filter((x) => key(x) === k)
    .sort((a, b) => (a.via?.az ?? "").localeCompare(b.via?.az ?? ""));
}

/** Nodes of the drawn diagram that a path passes through. Hidden types map to what is drawn. */
export function pathNodes(
  index: SnapshotIndex,
  p: Path,
  drawn: Set<string>,
): string[] {
  const out: string[] = [];
  const add = (id: string | null | undefined) => {
    if (id && drawn.has(id) && !out.includes(id)) out.push(id);
  };
  for (const h of p.hops ?? []) {
    const n = h.node ? index.nodes.get(h.node) : undefined;
    if (!n) continue;
    if (n.type === "eni") {
      const att = (index.relsBySource.get(n.id) ?? []).find(
        (r) => r.kind === "eni_attached_to",
      );
      add(att?.target);
      add(n.containment.parent);
    } else if (
      n.type === "network_acl" ||
      n.type === "security_group" ||
      n.type === "route_table"
    ) {
      continue;
    } else add(n.id);
  }
  add(p.destination.node);
  return out;
}
