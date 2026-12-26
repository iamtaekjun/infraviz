// What the canvas draws for a snapshot under the current rendering policy (SPEC §8.3).
// Pure function of (index, options) so it is unit-testable without a browser.
import type { NodeType, Relationship } from "../types/snapshot";
import { policyOf } from "../render/policy";
import { type SnapshotIndex, isWithin, shortId } from "./model";

export interface Ghost {
  id: string;
  type: NodeType;
  label: string;
  parent: string | null; // parent in the old snapshot
}

export interface ViewOptions {
  scope: string | null; // containment subtree to draw; null = whole snapshot
  showAttachments: boolean;
  expandedTargetGroups: ReadonlySet<string>;
  ghosts?: Ghost[]; // removed resources drawn in diff mode (SPEC §8.8); not snapshot nodes
}

export type ViewNode = {
  id: string;
  type: NodeType;
  label: string;
  parent: string | null; // nearest drawn ancestor
  container: boolean;
  derived: boolean; // containment certainty
  unresolved: number;
  findings: number;
  forced?: boolean; // hidden type drawn because a traffic edge needs an endpoint
  ghost?: boolean; // removed since the old snapshot (diff mode)
};

export type ViewEdge = {
  id: string;
  source: string;
  target: string;
  label?: string;
  derived: boolean;
  relIds: string[]; // original relationships this edge stands for
  attachment: boolean;
};

export interface View {
  nodes: ViewNode[];
  edges: ViewEdge[]; // traffic edges: part of the layout
  overlay: ViewEdge[]; // network_attachment edges: drawn on top, never laid out
}

function isDerived(...rels: Relationship[]): boolean {
  return rels.some((r) => r.certainty === "derived");
}

export function computeView(index: SnapshotIndex, opts: ViewOptions): View {
  const inScope = (id: string) => isWithin(index, id, opts.scope);
  const drawn = new Set<string>();
  const forced = new Set<string>();

  const isShownType = (id: string): boolean => {
    const n = index.nodes.get(id);
    if (!n) return false;
    const v = policyOf(n.type).visibility;
    return (
      v === "shown" ||
      (n.type === "target_group" && opts.expandedTargetGroups.has(id))
    );
  };
  for (const id of index.nodes.keys())
    if (inScope(id) && isShownType(id)) drawn.add(id);

  // A hidden ENI that a traffic edge points to is shown through the resource it belongs to,
  // using only recorded facts: eni_attached_to, or an ECS service's running_task_eni_ids.
  const taskEniOwner = new Map<string, string>();
  for (const n of index.nodes.values())
    if (n.type === "ecs_service")
      for (const eni of n.properties.running_task_eni_ids ?? [])
        taskEniOwner.set(eni, n.id);
  const display = (id: string): string => {
    if (drawn.has(id) || forced.has(id)) return id;
    const n = index.nodes.get(id);
    if (n?.type === "eni") {
      const att = (index.relsBySource.get(id) ?? []).find(
        (r) => r.kind === "eni_attached_to",
      );
      if (att && drawn.has(att.target)) return att.target;
      const owner = taskEniOwner.get(shortId(id));
      if (owner && drawn.has(owner)) return owner;
    }
    // Trim stubs exist to show what in-scope resources refer to, so they are drawn even though
    // they sit outside the drawn scope (SPEC §5.4).
    if (inScope(id) || n?.out_of_scope) forced.add(id);
    return id;
  };

  const edges = new Map<string, ViewEdge>();
  const addEdge = (e: ViewEdge) => {
    if (e.source === e.target) return;
    const key = `${e.source}|${e.target}|${e.label ?? ""}`;
    const prev = edges.get(key);
    if (prev) {
      prev.relIds = [...new Set([...prev.relIds, ...e.relIds])];
      prev.derived = prev.derived || e.derived;
    } else edges.set(key, { ...e, id: `edge:${key}` });
  };

  for (const rel of index.rels.values()) {
    if (rel.kind === "listener_forwards") {
      const tg = rel.target;
      if (opts.expandedTargetGroups.has(tg)) {
        addEdge({
          id: "",
          source: rel.source,
          target: tg,
          label: listenerPort(rel),
          derived: isDerived(rel),
          relIds: [rel.id],
          attachment: false,
        });
        continue;
      }
      const tgNode = index.nodes.get(tg);
      const tgName = tgNode?.name ?? shortId(tg);
      for (const t of (index.relsBySource.get(tg) ?? []).filter(
        (r) => r.kind === "targets",
      )) {
        const port = discriminator(t);
        addEdge({
          id: "",
          source: rel.source,
          target: display(t.target),
          label: `${listenerPort(rel)} → ${tgName}${port ? `:${port}` : ""}`,
          derived: isDerived(rel, t),
          relIds: [rel.id, t.id],
          attachment: false,
        });
      }
    } else if (rel.kind === "targets" || rel.kind === "service_registers") {
      const tg = rel.kind === "targets" ? rel.source : rel.target;
      if (!opts.expandedTargetGroups.has(tg)) continue;
      addEdge({
        id: "",
        source: rel.source,
        target: display(rel.target),
        derived: isDerived(rel),
        relIds: [rel.id],
        attachment: false,
      });
    }
  }

  const overlay: ViewEdge[] = [];
  if (opts.showAttachments) {
    for (const rel of index.rels.values()) {
      if (rel.kind === "lb_in_subnet" || rel.kind === "configured_in_subnet") {
        overlay.push(attachmentEdge(rel.source, rel.target, [rel], rel.kind));
      } else if (rel.kind === "eni_attached_to") {
        const deviceIndex = rel.properties?.device_index;
        if (deviceIndex === 0) continue;
        const inSubnet = (index.relsBySource.get(rel.source) ?? []).find(
          (r) => r.kind === "eni_in_subnet",
        );
        if (inSubnet)
          overlay.push(
            attachmentEdge(
              rel.target,
              inSubnet.target,
              [rel, inSubnet],
              "secondary attachment",
            ),
          );
      }
    }
  }

  const all = new Set([...drawn, ...forced]);
  const viewEdges = [...edges.values()].filter(
    (e) => all.has(e.source) && all.has(e.target),
  );
  const nodes: ViewNode[] = [];
  const addWithAncestors = (id: string) => {
    let cur: string | null = id;
    while (cur && inScope(cur)) {
      all.add(cur);
      cur = index.nodes.get(cur)?.containment.parent ?? null;
    }
  };
  for (const id of [...all]) addWithAncestors(id);
  for (const id of all) {
    const n = index.nodes.get(id)!;
    let parent = n.containment.parent ?? null;
    while (parent && !all.has(parent))
      parent = index.nodes.get(parent)?.containment.parent ?? null;
    if (opts.scope && id === opts.scope) parent = null;
    nodes.push({
      id,
      type: n.type,
      label: n.name,
      parent,
      container: policyOf(n.type).container,
      derived: n.containment.certainty === "derived",
      unresolved: index.unresolvedBySubject.get(id)?.length ?? 0,
      findings: index.findingsByResource.get(id)?.length ?? 0,
      forced: forced.has(id) || undefined,
    });
  }
  for (const g of opts.ghosts ?? []) {
    if (all.has(g.id) || policyOf(g.type).visibility !== "shown") continue;
    let parent = g.parent;
    while (parent && !all.has(parent))
      parent = index.nodes.get(parent)?.containment.parent ?? null;
    if (!parent && opts.scope) continue;
    nodes.push({
      id: g.id,
      type: g.type,
      label: g.label,
      parent,
      container: false,
      derived: false,
      unresolved: 0,
      findings: 0,
      ghost: true,
    });
  }
  return {
    nodes: nodes.sort((a, b) => a.id.localeCompare(b.id)),
    edges: viewEdges.sort((a, b) => a.id.localeCompare(b.id)),
    overlay: overlay.filter((e) => all.has(e.source) && all.has(e.target)),
  };

  function attachmentEdge(
    source: string,
    target: string,
    rels: Relationship[],
    label: string,
  ): ViewEdge {
    return {
      id: `attachment:${rels.map((r) => r.id).join("|")}`,
      source,
      target,
      label,
      derived: isDerived(...rels),
      relIds: rels.map((r) => r.id),
      attachment: true,
    };
  }
}

/** Relationship id = rel:{category}:{kind}:{source}:{target}[:{discriminator}] (SPEC §4.3). */
export function discriminator(rel: Relationship): string {
  const prefix = `rel:${rel.category}:${rel.kind}:${rel.source}:${rel.target}`;
  return rel.id.startsWith(`${prefix}:`) ? rel.id.slice(prefix.length + 1) : "";
}

function listenerPort(rel: Relationship): string {
  // listener_forwards discriminator = {listener_port}:{priority}:{action_order} (SPEC §4.8)
  return discriminator(rel).split(":")[0] ?? "";
}
