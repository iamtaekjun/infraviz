import { describe, expect, it } from "vitest";
import sample from "../../../examples/sample-snapshot.json";
import { loadSnapshot } from "./validate";

const clone = () => structuredClone(sample) as unknown as Record<string, any>;

describe("loadSnapshot", () => {
  it("accepts the sample snapshot (ajv 2020-12 + integrity 1-3)", () => {
    const r = loadSnapshot(clone());
    expect(r.ok ? "ok" : r).toBe("ok");
  });

  it("rejects another MAJOR version with a migrate hint", () => {
    const doc = clone();
    doc.schema_version = "3.0";
    expect(loadSnapshot(doc)).toMatchObject({
      ok: false,
      kind: "major_mismatch",
    });
  });

  // SPEC §13-22: a newer MINOR may add node types and enum values; the Viewer loads them.
  it("accepts a node type it does not know and still checks its parent", () => {
    const doc = clone();
    const leaf = doc.nodes.find((n: any) => n.type === "ec2_instance");
    leaf.type = "dynamodb_table";
    leaf.properties = { table_class: "STANDARD" };
    expect(loadSnapshot(structuredClone(doc)).ok).toBe(true);
    leaf.containment.parent = "arn:missing";
    expect(loadSnapshot(doc)).toMatchObject({ ok: false, kind: "integrity" });
  });

  it("accepts enum values it does not know", () => {
    const doc = clone();
    doc.relationships[0].certainty = "inferred_by_newer_cli";
    doc.collection.operations[0].status = "throttled_forever";
    expect(loadSnapshot(doc).ok).toBe(true);
  });

  it("still rejects a known node type with the wrong shape", () => {
    const doc = clone();
    delete doc.nodes.find((n: any) => n.type === "subnet").properties;
    expect(loadSnapshot(doc)).toMatchObject({ ok: false, kind: "schema" });
  });

  it("detects dangling relationships", () => {
    const doc = clone();
    doc.relationships[0].target = "arn:missing";
    expect(loadSnapshot(doc)).toMatchObject({ ok: false, kind: "integrity" });
  });

  it("detects disallowed parent types", () => {
    const doc = clone();
    const vpc = doc.nodes.find((n: any) => n.type === "vpc");
    doc.nodes.find((n: any) => n.type === "ec2_instance").containment.parent =
      vpc.id;
    expect(loadSnapshot(doc)).toMatchObject({ ok: false, kind: "integrity" });
  });
});
