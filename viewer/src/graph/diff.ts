// Diff overlay for the canvas (SPEC §8.8): added green, removed red ghosts, changed yellow.
import type { Change, SnapshotDiff } from "../types/diff";
import type { NodeType } from "../types/snapshot";
import type { SnapshotIndex } from "./model";
import type { Ghost } from "./visible";

export type DiffStatus = "added" | "removed" | "changed";

export const CLASS_LABEL: Record<string, string> = {
  exposure_change: "Exposure",
  resource_added: "Added",
  resource_removed: "Removed",
  containment_changed: "Moved",
  attachment_changed: "Attachments",
  traffic_changed: "Traffic",
  rule_changed: "Rules",
  property_changed: "Other properties",
};

export function visibleChanges(
  diff: SnapshotDiff,
  showVolatile: boolean,
): Change[] {
  return [
    ...(diff.changes ?? []),
    ...(showVolatile ? (diff.volatile_changes ?? []) : []),
  ];
}

export function nodeStatus(
  index: SnapshotIndex,
  changes: Change[],
): { status: Map<string, DiffStatus>; ghosts: Ghost[] } {
  const status = new Map<string, DiffStatus>();
  const ghosts: Ghost[] = [];
  const mark = (id: string | undefined | null, s: DiffStatus) => {
    if (id && index.nodes.has(id) && !status.has(id)) status.set(id, s);
  };
  for (const c of changes) {
    if (c.classification === "resource_added") mark(c.subject, "added");
  }
  for (const c of changes) {
    switch (c.classification) {
      case "resource_removed": {
        const before = c.before as {
          type: NodeType;
          name: string;
          containment: { parent: string | null };
        };
        ghosts.push({
          id: c.subject,
          type: before.type,
          label: before.name,
          parent: before.containment.parent,
        });
        status.set(c.subject, "removed");
        break;
      }
      case "containment_changed":
      case "rule_changed":
      case "property_changed":
        mark(c.subject, "changed");
        break;
      case "attachment_changed":
      case "traffic_changed": {
        const rel = (c.after ?? c.before) as {
          source?: string;
          target?: string;
        } | null;
        mark(rel?.source, "changed");
        break;
      }
      default:
        break;
    }
  }
  return { status, ghosts };
}

/** Where a change leads when it is clicked. */
export function changeTarget(
  c: Change,
):
  | { kind: "node"; id: string }
  | { kind: "edge"; relIds: string[] }
  | { kind: "path"; id: string }
  | null {
  if (c.subject.startsWith("rel:"))
    return { kind: "edge", relIds: [c.subject] };
  if (c.subject.startsWith("path:")) return { kind: "path", id: c.subject };
  if (c.subject.startsWith("finding:")) {
    const f = (c.after ?? c.before) as {
      path_id?: string | null;
      resource_ids?: string[];
    } | null;
    if (f?.path_id) return { kind: "path", id: f.path_id };
    return f?.resource_ids?.[0]
      ? { kind: "node", id: f.resource_ids[0] }
      : null;
  }
  return { kind: "node", id: c.subject };
}
