// Read-only indexes over a validated snapshot. The Viewer never derives new facts (SPEC §2).
import type {
  CollectionOperation,
  Finding,
  NodeType,
  Relationship,
  Snapshot,
  Unresolved,
} from "../types/snapshot";

export type AnyNode = NonNullable<Snapshot["nodes"]>[number];

export interface SnapshotIndex {
  snap: Snapshot;
  nodes: Map<string, AnyNode>;
  children: Map<string, string[]>;
  rels: Map<string, Relationship>;
  relsBySource: Map<string, Relationship[]>;
  relsByTarget: Map<string, Relationship[]>;
  unresolvedBySubject: Map<string, Unresolved[]>;
  findingsByResource: Map<string, Finding[]>;
  roots: string[];
}

function push<K, V>(map: Map<K, V[]>, key: K, value: V): void {
  const list = map.get(key);
  if (list) list.push(value);
  else map.set(key, [value]);
}

export function buildIndex(snap: Snapshot): SnapshotIndex {
  const nodes = new Map<string, AnyNode>();
  const children = new Map<string, string[]>();
  const roots: string[] = [];
  for (const n of snap.nodes ?? []) nodes.set(n.id, n);
  for (const n of snap.nodes ?? []) {
    const parent = n.containment.parent;
    if (parent && nodes.has(parent)) push(children, parent, n.id);
    else roots.push(n.id);
  }
  for (const list of children.values()) list.sort(byTypeThenName(nodes));
  const rels = new Map<string, Relationship>();
  const relsBySource = new Map<string, Relationship[]>();
  const relsByTarget = new Map<string, Relationship[]>();
  for (const r of snap.relationships ?? []) {
    rels.set(r.id, r);
    push(relsBySource, r.source, r);
    push(relsByTarget, r.target, r);
  }
  const unresolvedBySubject = new Map<string, Unresolved[]>();
  for (const u of snap.unresolved ?? [])
    push(unresolvedBySubject, u.subject, u);
  const findingsByResource = new Map<string, Finding[]>();
  for (const f of snap.findings ?? [])
    for (const id of f.resource_ids) push(findingsByResource, id, f);
  return {
    snap,
    nodes,
    children,
    rels,
    relsBySource,
    relsByTarget,
    unresolvedBySubject,
    findingsByResource,
    roots,
  };
}

const TYPE_ORDER: NodeType[] = [
  "account",
  "region",
  "vpc",
  "aws_managed_network",
  "az",
  "subnet",
  "internet_gateway",
  "egress_only_internet_gateway",
  "nat_gateway",
  "vpc_endpoint",
  "load_balancer",
  "target_group",
  "ec2_instance",
  "ecs_cluster",
  "ecs_service",
  "lambda_function",
  "rds_instance",
  "s3_bucket",
  "eni",
  "security_group",
  "route_table",
  "network_acl",
  "external_target",
  "internet",
];

function byTypeThenName(nodes: Map<string, AnyNode>) {
  return (a: string, b: string): number => {
    const na = nodes.get(a)!;
    const nb = nodes.get(b)!;
    const t = TYPE_ORDER.indexOf(na.type) - TYPE_ORDER.indexOf(nb.type);
    return t !== 0 ? t : na.name.localeCompare(nb.name);
  };
}

export function ancestors(index: SnapshotIndex, id: string): string[] {
  const out: string[] = [];
  let cur = index.nodes.get(id)?.containment.parent ?? null;
  while (cur && index.nodes.has(cur) && !out.includes(cur)) {
    out.push(cur);
    cur = index.nodes.get(cur)!.containment.parent ?? null;
  }
  return out;
}

export function isWithin(
  index: SnapshotIndex,
  id: string,
  scope: string | null,
): boolean {
  return scope === null || id === scope || ancestors(index, id).includes(scope);
}

/** AWS short ID (vpc-…, subnet-…) from an ARN-style node id; used for display and lookups. */
export function shortId(id: string): string {
  const s3 = /^arn:[^:]+:s3:::(.+)$/.exec(id);
  if (s3) return s3[1];
  const tail = id.split("/").pop() ?? id;
  return tail.split(":").pop() ?? tail;
}

export function operationsFor(
  index: SnapshotIndex,
  nodeType: NodeType,
): CollectionOperation[] {
  const services = (index.snap.collection?.summary ?? [])
    .filter((s) => (s.affected_node_types ?? []).includes(nodeType))
    .map((s) => s.service);
  return (index.snap.collection?.operations ?? []).filter((o) =>
    services.includes(o.service),
  );
}
