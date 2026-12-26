/* eslint-disable */
/** Generated from schema/diff.schema.json by scripts/gen-types.mjs. Do not edit. */

/**
 * Priority order of SPEC §8.8 (exposure changes first).
 */
export type ChangeClass =
  | "exposure_change"
  | "resource_added"
  | "resource_removed"
  | "containment_changed"
  | "attachment_changed"
  | "traffic_changed"
  | "rule_changed"
  | "property_changed";

export interface SnapshotDiff {
  changes?: Change[];
  diff_version?: string;
  new: SnapshotRef;
  old: SnapshotRef;
  replacement_candidates?: ReplacementCandidate[];
  volatile_changes?: Change[];
}
export interface Change {
  after?: {
    [k: string]: unknown;
  };
  before?: {
    [k: string]: unknown;
  };
  classification: ChangeClass;
  id: string;
  impact?: string[];
  node_type?: string | null;
  subject: string;
  summary: string;
  volatile?: boolean;
}
export interface SnapshotRef {
  account_id: string;
  generated_at: string;
  node_count: number;
  redaction_level: string;
  relationship_count: number;
  salt_fingerprint: string | null;
  schema_version: string;
}
/**
 * Removed + added resources that look like a replacement. Display grouping only.
 */
export interface ReplacementCandidate {
  added: string;
  heuristic?: boolean;
  name: string;
  node_type: string;
  removed: string;
}
