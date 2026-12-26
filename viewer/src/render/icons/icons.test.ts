import { describe, expect, it } from "vitest";
import { POLICY } from "../policy";
import { FAMILY, SHAPE } from ".";

describe("resource glyphs", () => {
  it("give every resource type a family and its own shape", () => {
    const resources = Object.entries(POLICY)
      .filter(([type, p]) => !p.container && type !== "internet")
      .map(([type]) => type as keyof typeof POLICY);
    for (const type of resources) {
      expect(FAMILY[type], type).toBeDefined();
      expect(SHAPE[type], type).toBeDefined();
    }
    const shapes = resources.map((t) => SHAPE[t]);
    expect(new Set(shapes).size).toBe(shapes.length);
  });
});
