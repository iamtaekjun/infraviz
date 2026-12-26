// Viewer performance (SPEC §10.5). Runs only when PERF_SIZES is set, e.g. PERF_SIZES="S M L".
// Fixtures come from tools/gen_synthetic.py --mode snapshot (see `make perf`).
import { expect, test } from "@playwright/test";
import { appendFileSync, existsSync } from "node:fs";
import { fileURLToPath } from "node:url";

const SIZES = (process.env.PERF_SIZES ?? "").split(/\s+/).filter(Boolean);
const FACTOR = Number(process.env.PERF_FACTOR ?? "1"); // CI uses 2 (regression guard)
const TARGET = {
  load: { S: 2000, M: 5000, L: 15000 },
  table: { S: 1000, M: 1000, L: 2000 },
  scoped: { S: 3000, M: 3000, L: 3000 },
} as const;
const fixture = (size: string) =>
  fileURLToPath(
    new URL(`../perf-fixtures/synthetic-${size}.json`, import.meta.url),
  );

for (const size of SIZES as ("S" | "M" | "L")[]) {
  test(`viewer performance ${size}`, async ({ page }, info) => {
    test.skip(
      !existsSync(fixture(size)),
      `run make perf to create ${fixture(size)}`,
    );
    test.setTimeout(180_000);
    await page.goto("/");
    await page.getByTestId("file-input").setInputFiles(fixture(size));
    await page.waitForFunction(
      () => document.body.dataset.loadMs !== undefined,
      null,
      {
        timeout: 120_000,
      },
    );
    const load = Number(
      await page.evaluate(() => document.body.dataset.loadMs),
    );

    if (size !== "S") {
      // Above 1,000 drawable nodes the viewer asks for a scope instead of laying out (§10.5).
      await expect(page.locator(".canvas-message")).toBeVisible();
    }

    await page.getByRole("tab", { name: "Table" }).click();
    const tableStart = Date.now();
    await page.locator("select").selectOption("eni");
    await expect(page.locator(".table-row").first()).toBeVisible();
    const table = Date.now() - tableStart;

    // Scoped layout: draw one VPC (<= 500 nodes).
    await page.getByRole("tab", { name: "Tree" }).click();
    const vpcRow = page
      .locator('[data-testid^="tree-arn:aws:ec2"][data-testid*=":vpc/"]')
      .first();
    await vpcRow.hover();
    await page.evaluate(() => delete document.body.dataset.layout);
    await vpcRow.getByRole("button", { name: /^Draw/ }).click();
    await page.waitForFunction(
      () => document.body.dataset.layout === "ready",
      null,
      {
        timeout: 60_000,
      },
    );
    const scoped = Number(
      await page.evaluate(() => document.body.dataset.layoutMs),
    );
    const scopedNodes = Number(
      await page.evaluate(() => document.body.dataset.layoutNodes),
    );

    const line = JSON.stringify({ size, load, table, scoped, scopedNodes });
    info.annotations.push({ type: "perf", description: line });
    if (process.env.PERF_LOG) appendFileSync(process.env.PERF_LOG, `${line}\n`);
    expect(scopedNodes).toBeLessThanOrEqual(500);
    expect(load).toBeLessThan(TARGET.load[size] * FACTOR);
    expect(table).toBeLessThan(TARGET.table[size] * FACTOR);
    expect(scoped).toBeLessThan(TARGET.scoped[size] * FACTOR);
  });
}
