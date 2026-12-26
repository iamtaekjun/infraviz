// Generates TS types from ../schema/*.schema.json (do not edit the output).
import { readFile, writeFile } from "node:fs/promises";
import { compile } from "json-schema-to-typescript";

const TARGETS = [
  ["snapshot.schema.json", "Snapshot", "snapshot.ts"],
  ["diff.schema.json", "SnapshotDiff", "diff.ts"],
];
const check = process.argv.includes("--check");
let stale = false;

for (const [schemaFile, name, outFile] of TARGETS) {
  const schemaPath = new URL(`../../schema/${schemaFile}`, import.meta.url);
  const outPath = new URL(`../src/types/${outFile}`, import.meta.url);
  const schema = JSON.parse(await readFile(schemaPath, "utf8"));
  const ts = await compile(schema, name, {
    bannerComment: `/* eslint-disable */\n/** Generated from schema/${schemaFile} by scripts/gen-types.mjs. Do not edit. */`,
    additionalProperties: false,
    unreachableDefinitions: false,
    style: { singleQuote: false, semi: true, printWidth: 100 },
  });
  if (check) {
    const current = await readFile(outPath, "utf8").catch(() => "");
    if (current !== ts) {
      console.error(
        `src/types/${outFile} is out of date (run \`make schema\`)`,
      );
      stale = true;
    }
  } else {
    await writeFile(outPath, ts);
  }
}
if (stale) process.exit(1);
