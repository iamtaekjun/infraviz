// Phase 2a-2 viewer checks: findings, paths, AZ comparison, canvas highlight (SPEC §8.7).
import { expect, test, type Page } from "@playwright/test";
import { fileURLToPath } from "node:url";

const golden = (name: string) =>
  fileURLToPath(
    new URL(`../../cli/tests/golden/data/${name}.json`, import.meta.url),
  );

async function open(page: Page, file: string) {
  await page.goto("/");
  if (file === "sample")
    await page.getByText("View the sample account").click();
  else await page.getByTestId("file-input").setInputFiles(file);
  await page.waitForFunction(() => document.body.dataset.layout === "ready");
  await expect(page.locator(".react-flow__node").first()).toBeVisible();
}

async function openFinding(page: Page, rule: string) {
  await page.getByRole("tab", { name: /Findings/ }).click();
  await page
    .locator(`[data-testid="finding"][data-rule="${rule}"]`)
    .first()
    .getByTestId("open-finding")
    .click();
  await expect(page.getByTestId("path-detail")).toBeVisible();
}

test("selecting a load balancer path shows AZ tabs, hops and the highlighted route", async ({
  page,
}) => {
  await open(page, "sample");
  await expect(page.getByRole("tab", { name: /Findings/ })).toContainText("2");
  await openFinding(page, "NET-002");
  await expect(page.getByTestId("az-tab")).toHaveCount(2);
  const rows = page.getByTestId("hop-row");
  await expect(rows).toHaveCount(6);
  await expect(rows.first()).toHaveAttribute("data-hop", "lb_public_node");
  await expect(page.getByTestId("path-verdict")).toHaveText(
    "Reachable by configuration",
  );
  await expect(page.getByTestId("internet-node")).toBeVisible();
  await expect(page.locator('[data-type="load_balancer"]')).toHaveClass(
    /is-on-path/,
  );
  await expect(
    page.locator(".edge-label", { hasText: "TCP 443" }),
  ).toBeVisible();

  const second = page.getByTestId("az-tab").nth(1);
  await second.click();
  await expect(second).toHaveAttribute("aria-selected", "true");
  await expect(page.getByTestId("hop-row")).toHaveCount(6);
});

test("AZ comparison points out a zone that disagrees (T28)", async ({
  page,
}) => {
  await open(page, golden("P-T28"));
  await openFinding(page, "NET-002");
  await expect(page.getByTestId("az-tab")).toHaveCount(3);
  await expect(page.getByTestId("az-mismatch")).toBeVisible();
  await expect(page.locator(".az-tab.is-blocked")).toHaveCount(1);
});

test("RDS candidate subnets can be expanded (T33)", async ({ page }) => {
  await open(page, golden("P-T33"));
  await page.getByRole("tab", { name: /Findings/ }).click();
  await page.getByRole("tab", { name: /Paths/ }).click();
  await page.getByTestId("path-row").first().click();
  const route = page.locator(
    '[data-testid="hop-row"][data-hop="route_to_internet"]',
  );
  await expect(route.getByTestId("candidates").locator("li")).toHaveCount(2);
  await expect(route.locator(".result.is-unknown").first()).toBeVisible();
  await expect(page.getByTestId("path-verdict")).toHaveText(
    "Cannot be determined",
  );
});

test("port segments are listed when a path splits (T36)", async ({ page }) => {
  await open(page, golden("P-T36"));
  await openFinding(page, "NET-001");
  await expect(page.getByTestId("segments").locator("tbody tr")).toHaveCount(3);
  await expect(page.getByTestId("path-verdict")).toHaveText("Partly reachable");
});

test("path list filters and resource detail lead to the same paths", async ({
  page,
}) => {
  await open(page, "sample");
  await page.getByRole("tab", { name: /Findings/ }).click();
  await page.getByRole("tab", { name: /Paths/ }).click();
  await expect(page.getByTestId("path-row")).toHaveCount(7);
  await page.getByLabel("Verdict").selectOption("blocked");
  await expect(page.getByTestId("path-row")).toHaveCount(1);
  await page.getByLabel("Verdict").selectOption("all");
  await page.getByLabel("Port").fill("5432");
  await expect(page.getByTestId("path-row")).toHaveCount(1);

  await page.getByRole("tab", { name: "Diagram" }).click();
  await page.locator('[data-type="load_balancer"]').click();
  await page.getByRole("tab", { name: "Findings" }).last().click();
  await expect(page.getByTestId("inbound-paths").locator("li")).toHaveCount(2);
});
