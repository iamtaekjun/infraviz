// ELK input from a View (SPEC §8.3: containment tree + traffic edges only; overlay edges excluded).
import type { ElkExtendedEdge, ElkNode } from "elkjs/lib/elk-api";
import type { View } from "../graph/visible";
import { policyOf } from "../render/policy";

export const RESOURCE_SIZE = { width: 176, height: 52 };
export const SMALL_SIZE = { width: 136, height: 38 };
export const EMPTY_CONTAINER = { width: 200, height: 84 };
const CONTAINER_PADDING = "[top=40,left=16,bottom=16,right=16]";
const GROUP_PADDING = "[top=32,left=12,bottom=12,right=12]";

/** Resources outside any VPC have no traffic structure among themselves, so the
 * layered algorithm stacks them in one column. Inside these containers they are
 * grouped by type and packed into rows instead (PROPOSALS P-002). */
const PACKED_CONTAINERS = new Set(["aws_managed_network"]);

/** Layout-only boxes, one per resource type inside a packed container. */
export const GROUP_PREFIX = "group:";
export interface TypeGroup {
  id: string;
  parent: string;
  type: string;
  box: Box;
}

export interface Box {
  x: number; // relative to the drawn parent
  y: number;
  width: number;
  height: number;
}

export type Layout = Map<string, Box>;

const ROOT_OPTIONS: Record<string, string> = {
  "elk.algorithm": "layered",
  "elk.direction": "RIGHT",
  "elk.hierarchyHandling": "INCLUDE_CHILDREN",
  "elk.layered.spacing.nodeNodeBetweenLayers": "56",
  "elk.spacing.nodeNode": "20",
  "elk.spacing.componentComponent": "28",
  "elk.separateConnectedComponents": "true",
  "elk.aspectRatio": "1.8",
  "elk.edgeRouting": "ORTHOGONAL",
};

export function toElk(view: View): ElkNode {
  const byParent = new Map<string | null, string[]>();
  for (const n of view.nodes) {
    const list = byParent.get(n.parent) ?? [];
    list.push(n.id);
    byParent.set(n.parent, list);
  }
  const lookup = new Map(view.nodes.map((n) => [n.id, n]));
  const packed = new Set<string>(); // nodes laid out inside a packed container
  const build = (id: string): ElkNode => {
    const n = lookup.get(id)!;
    const kids = byParent.get(id) ?? [];
    if (n.container && PACKED_CONTAINERS.has(n.type)) {
      const byType = new Map<string, string[]>();
      for (const k of kids) {
        const type = lookup.get(k)!.type;
        byType.set(type, [...(byType.get(type) ?? []), k]);
      }
      const groups = [...byType.entries()].sort(
        (a, b) => b[1].length - a[1].length || a[0].localeCompare(b[0]),
      );
      const descend = (k: string) => {
        packed.add(k);
        for (const c of byParent.get(k) ?? []) descend(c);
      };
      kids.forEach(descend);
      return {
        id,
        layoutOptions: {
          "elk.padding": CONTAINER_PADDING,
          "elk.hierarchyHandling": "SEPARATE_CHILDREN",
          "elk.algorithm": "rectpacking",
          "elk.aspectRatio": "1.8",
          "elk.spacing.nodeNode": "20",
          "elk.nodeSize.constraints": "MINIMUM_SIZE",
          "elk.nodeSize.minimum": `(${EMPTY_CONTAINER.width},${EMPTY_CONTAINER.height})`,
        },
        children: groups.map(([type, ids]) => ({
          id: `${GROUP_PREFIX}${id}:${type}`,
          layoutOptions: {
            "elk.padding": GROUP_PADDING,
            "elk.algorithm": "rectpacking",
            "elk.aspectRatio": "2.4",
            "elk.spacing.nodeNode": "12",
          },
          children: [...ids]
            .sort((a, b) =>
              lookup.get(a)!.label.localeCompare(lookup.get(b)!.label),
            )
            .map(build),
        })),
      };
    }
    if (n.container) {
      return {
        id,
        layoutOptions: {
          "elk.padding": CONTAINER_PADDING,
          "elk.nodeSize.constraints": "MINIMUM_SIZE",
          "elk.nodeSize.minimum": `(${EMPTY_CONTAINER.width},${EMPTY_CONTAINER.height})`,
          "elk.aspectRatio": "1.6",
        },
        children: kids.map(build),
      };
    }
    const size = policyOf(n.type).small ? SMALL_SIZE : RESOURCE_SIZE;
    return { id, ...size };
  };
  const children = (byParent.get(null) ?? []).map(build);
  // ELK routes are not used for drawing (React Flow draws the edges), and edges into a
  // separately laid out container are not supported, so they are left out of the layout.
  const edges: ElkExtendedEdge[] = view.edges
    .filter((e) => !packed.has(e.source) && !packed.has(e.target))
    .map((e) => ({
      id: e.id,
      sources: [e.source],
      targets: [e.target],
    }));
  return {
    id: "__root__",
    layoutOptions: ROOT_OPTIONS,
    children,
    edges,
  };
}

/** Node boxes relative to their drawn parent. Group boxes are kept under their own ids
 * and the resources inside a group are shifted so they stay relative to the container. */
export function fromElk(root: ElkNode): Layout {
  const out: Layout = new Map();
  const walk = (n: ElkNode, dx: number, dy: number) => {
    for (const c of n.children ?? []) {
      const box = {
        x: (c.x ?? 0) + dx,
        y: (c.y ?? 0) + dy,
        width: c.width ?? 0,
        height: c.height ?? 0,
      };
      out.set(c.id, box);
      if (c.id.startsWith(GROUP_PREFIX)) walk(c, box.x, box.y);
      else walk(c, 0, 0);
    }
  };
  walk(root, 0, 0);
  return out;
}

export function typeGroups(layout: Layout): TypeGroup[] {
  const out: TypeGroup[] = [];
  for (const [id, box] of layout) {
    if (!id.startsWith(GROUP_PREFIX)) continue;
    const rest = id.slice(GROUP_PREFIX.length);
    const cut = rest.lastIndexOf(":");
    out.push({
      id,
      parent: rest.slice(0, cut),
      type: rest.slice(cut + 1),
      box,
    });
  }
  return out;
}
