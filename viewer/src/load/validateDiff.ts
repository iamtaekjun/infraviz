// Diff file loading (SPEC §8.8). The CLI computes the diff; the viewer only shows it.
import Ajv2020 from "ajv/dist/2020";
import schema from "../../../schema/diff.schema.json";
import type { SnapshotDiff } from "../types/diff";
import type { Snapshot } from "../types/snapshot";
import { lenientSchema } from "./lenient";

const validate = new Ajv2020({
  allErrors: true,
  strict: false,
}).compile<SnapshotDiff>(lenientSchema(schema));

export type DiffLoad =
  | { ok: true; diff: SnapshotDiff; warning: string | null }
  | { ok: false; error: string };

export function loadDiff(doc: unknown, snapshot: Snapshot): DiffLoad {
  if (!validate(doc)) {
    const first = validate.errors?.[0];
    return {
      ok: false,
      error: `This is not an infraviz diff file (${first?.instancePath ?? ""} ${first?.message ?? ""}). Create one with "infraviz diff OLD NEW --out FILE".`,
    };
  }
  const meta = snapshot.metadata;
  const matches =
    doc.new.generated_at === meta.generated_at &&
    doc.new.account_id === meta.account_id &&
    doc.new.node_count === (snapshot.nodes ?? []).length &&
    doc.new.relationship_count === (snapshot.relationships ?? []).length;
  return {
    ok: true,
    diff: doc,
    warning: matches
      ? null
      : "This diff was not made against the open snapshot. Open the newer snapshot of the pair so changes line up with the diagram.",
  };
}
