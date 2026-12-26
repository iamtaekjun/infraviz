// Phase 2b viewer checks: diff list, canvas colours, ghosts (SPEC §8.8).
import { expect, test, type Page } from "@playwright/test";
import { fileURLToPath } from "node:url";

const golden = (name: string) =>
  fileURLToPath(
    new URL(`../../cli/tests/golden/data/${name}.json`, import.meta.url),
  );
const ARN = "arn:aws:ec2:ap-northeast-2:123456789012";

async function openWithDiff(page: Page, snapshot: string) {
  await page.goto("/");
  if (snapshot === "sample")
    await page.getByText("View the sample account").click();
  else await page.getByTestId("file-input").setInputFiles(snapshot);
  await page.waitForFunction(() => document.body.dataset.layout === "ready");
  await page.getByRole("tab", { name: "Diff" }).click();
  await page.getByTestId("diff-input").setInputFiles(golden("diff-sample"));
  await expect(page.getByTestId("diff-panel")).toBeVisible();
  await page.waitForFunction(() => document.body.dataset.layout === "ready");
}

test("diff tab lists changes by class and colours the canvas", async ({
  page,
}) => {
  await openWithDiff(page, golden("diff-new"));
  await expect(page.getByTestId("diff-group-exposure_change")).toHaveAttribute(
    "open",
    "",
  );
  await expect(
    page.getByTestId("diff-group-property_changed"),
  ).not.toHaveAttribute("open", "");
  await expect(page.getByTestId(`node-${ARN}:instance/i-web3`)).toHaveClass(
    /is-diff-added/,
  );
  await expect(page.getByTestId(`node-${ARN}:subnet/subnet-puba`)).toHaveClass(
    /is-diff-changed/,
  );
  const ghost = page.locator(".resource.is-diff-removed");
  await expect(ghost).toHaveCount(1);
  await expect(ghost).toContainText("thumbnailer");
  await expect(ghost).toContainText("Removed");
  await expect(page.locator(".note")).toHaveCount(0); // diff matches the open snapshot

  await page
    .getByTestId("diff-group-exposure_change")
    .getByTestId("diff-change")
    .filter({ hasText: "path to web-alb" })
    .first()
    .click();
  await expect(page.getByTestId("path-detail")).toBeVisible();
  await expect(page.getByTestId("path-verdict")).toHaveText("Blocked");
});

test("a diff for another snapshot is flagged", async ({ page }) => {
  await openWithDiff(page, "sample");
  await expect(page.getByTestId("diff-panel").locator(".note")).toContainText(
    "not made against",
  );
});

test("leaving the diff tab removes the diff colours", async ({ page }) => {
  await openWithDiff(page, golden("diff-new"));
  await page.getByRole("tab", { name: "Diagram" }).click();
  await page.waitForFunction(() => document.body.dataset.layout === "ready");
  await expect(page.locator(".is-diff-added, .is-diff-removed")).toHaveCount(0);
});
