import { describe, expect, it } from "vitest";
import {
  ERROR_CLASS_HELP,
  ERROR_CLASS_LABEL,
  STATUS_LABEL,
} from "../coverage/labels";
import { CLASS_LABEL } from "../graph/diff";
import { HOP_LABEL, VERDICT_LABEL } from "../graph/paths";
import { FAMILY_LABEL } from "../render/icons";
import { POLICY } from "../render/policy";
import { translate } from ".";
import { KO } from "./ko";

// Every source file as text (Vite resolves the glob at build time; no Node APIs needed).
const SOURCES = import.meta.glob<string>(
  ["../**/*.ts", "../**/*.tsx", "!../**/*.test.ts"],
  {
    query: "?raw",
    import: "default",
    eager: true,
  },
);

/** First-argument string literals of t(...) calls. */
function literalKeys(): string[] {
  const keys = new Set<string>();
  const call = /\bt\(\s*(["'`])((?:\\.|(?!\1).)*)\1/gs;
  for (const text of Object.values(SOURCES)) {
    for (const m of text.matchAll(call))
      keys.add(m[2].replaceAll('\\"', '"').replaceAll("\\'", "'"));
  }
  return [...keys];
}

// Strings that reach t() through tables or enum values rather than literals.
const TABLE_KEYS = [
  ...Object.values(POLICY).map((p) => p.label),
  ...Object.values(FAMILY_LABEL),
  ...Object.values(STATUS_LABEL),
  ...Object.values(ERROR_CLASS_LABEL),
  ...Object.values(ERROR_CLASS_HELP),
  ...Object.values(HOP_LABEL),
  ...Object.values(VERDICT_LABEL),
  ...Object.values(CLASS_LABEL),
  "Overview",
  "Network",
  "Relationships",
  "Findings",
  "Data quality",
  "Raw",
  "Attachments",
  "Traffic",
  "confirmed",
  "derived",
  "allow",
  "deny",
  "high",
  "medium",
  "low",
  "info",
  "pass",
  "fail",
  "unknown",
  "not applicable",
  "evaluated",
  "partially evaluated",
  "not evaluated",
  "{n} item",
  "{n} items",
];

const placeholders = (s: string) =>
  [...s.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort();

describe("Korean UI strings", () => {
  const keys = [...new Set([...literalKeys(), ...TABLE_KEYS])];

  it("cover every string the UI translates", () => {
    expect(keys.length).toBeGreaterThan(150);
    expect(keys.filter((k) => !(k in KO))).toEqual([]);
  });

  it("keep the same placeholders as the English source", () => {
    const wrong = Object.entries(KO).filter(
      ([en, ko]) => placeholders(en).join() !== placeholders(ko).join(),
    );
    expect(wrong).toEqual([]);
  });

  it("falls back to English and fills placeholders", () => {
    expect(translate("ko", "Diagram")).toBe("다이어그램");
    expect(translate("ko", "not in the dictionary")).toBe(
      "not in the dictionary",
    );
    expect(translate("en", "{n} rows", { n: 3 })).toBe("3 rows");
    expect(translate("ko", "{n} rows", { n: 3 })).toBe("3개 행");
  });
});
