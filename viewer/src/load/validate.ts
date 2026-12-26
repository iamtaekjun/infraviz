// Snapshot loading checks (SPEC §8.1, §4.11 errors 1-3).
// The Viewer never re-implements analysis; it only validates what the CLI produced.
import Ajv2020 from "ajv/dist/2020";
import schema from "../../../schema/snapshot.schema.json";
import topology from "../../../schema/topology.json";
import type { Snapshot } from "../types/snapshot";
import { lenientSchema } from "./lenient";

export const SUPPORTED_MAJOR = 2;

export type LoadResult =
  | { ok: true; snapshot: Snapshot }
  | { ok: false; kind: "major_mismatch"; version: string }
  | { ok: false; kind: "schema"; errors: string[] }
  | { ok: false; kind: "integrity"; errors: string[] };

const ajv = new Ajv2020({ allErrors: true, strict: false });
const validateSchema = ajv.compile<Snapshot>(lenientSchema(schema));

type Topology = {
  allowed_parents: Record<string, string[]>;
  relationship_rules: Record<
    string,
    { category: string; source_types: string[]; target_types: string[] }
  >;
};
const topo = topology as Topology;

export function checkIntegrity(snap: Snapshot): string[] {
  const errors: string[] = [];
  const allNodes = snap.nodes ?? [];
  const nodes = new Map(allNodes.map((n) => [n.id, n]));

  // 1. unique ids
  const dupes = (ids: string[], label: string) => {
    const seen = new Set<string>();
    for (const id of ids) {
      if (seen.has(id)) errors.push(`E1 duplicate ${label} id: ${id}`);
      seen.add(id);
    }
  };
  dupes(
    allNodes.map((n) => n.id),
    "node",
  );
  dupes(
    (snap.relationships ?? []).map((r) => r.id),
    "relationship",
  );
  dupes(
    (snap.paths ?? []).map((p) => p.id),
    "path",
  );
  dupes(
    (snap.findings ?? []).map((f) => f.id),
    "finding",
  );

  // 2. containment parent exists, allowed type, no cycles
  for (const n of allNodes) {
    const allowed = topo.allowed_parents[n.type];
    const parentId = n.containment.parent ?? null;
    // A type from a newer MINOR (SPEC §13-22): its parent must exist, its parent type is not judged.
    if (allowed === undefined) {
      if (parentId !== null && !nodes.has(parentId) && !n.out_of_scope)
        errors.push(`E2 node ${n.id} parent not found: ${parentId}`);
      continue;
    }
    if (parentId === null) {
      if (!allowed.includes(""))
        errors.push(`E2 node ${n.id} (${n.type}) has no parent`);
      continue;
    }
    const parent = nodes.get(parentId);
    // A trim stub may point at a container that was cut away (docs/QUESTIONS.md Q-018).
    if (!parent) {
      if (!n.out_of_scope)
        errors.push(`E2 node ${n.id} parent not found: ${parentId}`);
    } else if (!allowed.includes(parent.type))
      errors.push(
        `E2 node ${n.id} (${n.type}) parent type ${parent.type} not allowed`,
      );
  }
  for (const n of allNodes) {
    const seen = new Set<string>();
    let cur: string | null | undefined = n.id;
    while (cur && nodes.has(cur)) {
      if (seen.has(cur)) {
        errors.push(`E2 containment cycle at ${n.id}`);
        break;
      }
      seen.add(cur);
      cur = nodes.get(cur)?.containment.parent;
    }
  }

  // 3. relationship endpoints and (kind, source type, target type)
  for (const r of snap.relationships ?? []) {
    const src = nodes.get(r.source);
    const tgt = nodes.get(r.target);
    if (!src || !tgt) {
      errors.push(`E3 relationship ${r.id} dangling endpoint`);
      continue;
    }
    const rule = topo.relationship_rules[r.kind];
    const known = (t: string) => t in topo.allowed_parents;
    // Kinds or endpoint types from a newer MINOR (SPEC §13-22) are not judged here.
    if (!rule || !known(src.type) || !known(tgt.type)) continue;
    if (rule.category !== r.category)
      errors.push(`E3 relationship ${r.id} kind ${r.kind} has wrong category`);
    else if (
      !rule.source_types.includes(src.type) ||
      !rule.target_types.includes(tgt.type)
    )
      errors.push(
        `E3 relationship ${r.id} ${r.kind} not allowed for ${src.type} -> ${tgt.type}`,
      );
  }
  return errors;
}

export function loadSnapshot(doc: unknown): LoadResult {
  const version = String(
    (doc as { schema_version?: unknown })?.schema_version ?? "",
  );
  if (Number.parseInt(version.split(".")[0] ?? "", 10) !== SUPPORTED_MAJOR) {
    return { ok: false, kind: "major_mismatch", version };
  }
  if (!validateSchema(doc)) {
    const errors = (validateSchema.errors ?? []).map(
      (e) => `${e.instancePath} ${e.message}`,
    );
    return { ok: false, kind: "schema", errors };
  }
  const integrity = checkIntegrity(doc);
  if (integrity.length > 0)
    return { ok: false, kind: "integrity", errors: integrity };
  return { ok: true, snapshot: doc };
}
