// Writes public/THIRD_PARTY_NOTICES.txt from the production dependencies that end up in the
// viewer bundle (and therefore in the Python wheel). Runs before every build.
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const SOURCE_NOTES = {
  elkjs:
    "Distributed unmodified. Source code: https://github.com/kieler/elkjs (Eclipse Public License 2.0).",
};

const raw = execFileSync("pnpm", ["licenses", "list", "--prod", "--json"], {
  encoding: "utf8",
});
const byLicense = JSON.parse(raw);
const entries = [];
for (const [license, pkgs] of Object.entries(byLicense)) {
  for (const p of pkgs) {
    const path = (p.paths ?? [p.path])[0];
    const file =
      path && existsSync(path)
        ? readdirSync(path).find((f) => /^(licen[cs]e|copying)(\.|$)/i.test(f))
        : undefined;
    entries.push({
      name: p.name,
      version: (p.versions ?? [p.version]).join(", "),
      license,
      text: file ? readFileSync(join(path, file), "utf8").trim() : null,
    });
  }
}
entries.sort((a, b) => a.name.localeCompare(b.name));

const out = [
  "infraviz viewer: third-party notices",
  "",
  "The viewer bundle includes the following packages. infraviz itself is MIT licensed.",
  "",
];
for (const e of entries) {
  out.push("=".repeat(78), `${e.name} ${e.version}`, `License: ${e.license}`);
  if (SOURCE_NOTES[e.name]) out.push(SOURCE_NOTES[e.name]);
  out.push(
    "",
    e.text ?? `(no license file shipped; see the ${e.license} license text)`,
    "",
  );
}
writeFileSync(
  new URL("../public/THIRD_PARTY_NOTICES.txt", import.meta.url),
  out.join("\n"),
);
console.log(`THIRD_PARTY_NOTICES.txt: ${entries.length} packages`);
