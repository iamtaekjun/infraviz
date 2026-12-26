// Tolerant reader for MINOR schema versions (SPEC §4.10 and §13-22).
// The published schema stays strict. The Viewer validates against a copy where enum
// values are plain strings and a discriminated union also accepts an unknown tag, so a
// snapshot from a newer MINOR loads and unknown values are drawn in the "unknown" style.
type Json = unknown;
type Obj = Record<string, Json>;

const isObj = (v: Json): v is Obj =>
  typeof v === "object" && v !== null && !Array.isArray(v);

export function lenientSchema<T>(schema: T): T {
  return relax(structuredClone(schema)) as T;
}

function relax(node: Json): Json {
  if (Array.isArray(node)) return node.map(relax);
  if (!isObj(node)) return node;
  const out: Obj = {};
  for (const [k, v] of Object.entries(node)) {
    if (k === "enum") continue;
    out[k] = relax(v);
  }
  if ("enum" in node && !("type" in out)) out.type = "string";
  const disc = node.discriminator;
  if (isObj(disc) && isObj(disc.mapping) && Array.isArray(out.oneOf)) {
    // Known tag: the exact branch, as before. Unknown tag: any object with that tag.
    const prop = String(disc.propertyName);
    const known = Object.keys(disc.mapping);
    const { oneOf, discriminator: _unused, ...rest } = out;
    return {
      ...rest,
      if: { properties: { [prop]: { enum: known } }, required: [prop] },
      then: { oneOf },
      else: {
        type: "object",
        properties: { [prop]: { type: "string" } },
        required: [prop],
      },
    };
  }
  return out;
}

export const unknownLabel = (value: string) => `Unknown (${value})`;

/** Label for an enum value, or the unknown-style label when this Viewer predates it. */
export function labelOf(labels: Record<string, string>, value: string): string {
  return labels[value] ?? unknownLabel(value);
}
