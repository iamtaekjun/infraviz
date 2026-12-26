// Phase 1b DoD checks (SPEC §11). Fixtures: examples/ sample and cli golden snapshots.
import { expect, test, type Page } from "@playwright/test";
import { appendFileSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { synthetic } from "./synthetic";

const golden = (name: string) =>
  fileURLToPath(
    new URL(`../../cli/tests/golden/data/${name}.json`, import.meta.url),
  );
const ARN = "arn:aws:ec2:ap-northeast-2:123456789012";

async function ready(page: Page) {
  await page.waitForFunction(() => document.body.dataset.layout === "ready");
  // "ready" means the layout arrived; React Flow paints the nodes on the next render.
  await expect(page.locator(".react-flow__node").first()).toBeVisible();
}

async function open(
  page: Page,
  file: string | { name: string; buffer: Buffer },
) {
  await page.goto("/");
  if (file === "sample")
    await page.getByText("View the sample account").click();
  else
    await page
      .getByTestId("file-input")
      .setInputFiles(
        typeof file === "string"
          ? file
          : { ...file, mimeType: "application/json" },
      );
}

const node = (page: Page, id: string) => page.getByTestId(`node-${id}`);

/** Both boxes in one evaluate: the viewport may still be animating between two separate reads. */
async function boxes(page: Page, a: string, b: string) {
  return page.evaluate(
    ([x, y]) =>
      [x, y].map((id) => {
        const r = document
          .querySelector(`[data-testid="node-${id}"]`)!
          .getBoundingClientRect();
        return { x: r.x, y: r.y, width: r.width, height: r.height };
      }),
    [a, b],
  );
}

type Rect = { x: number; y: number; width: number; height: number };
function inside(inner: Rect, outer: Rect) {
  return (
    inner.x >= outer.x - 1 &&
    inner.y >= outer.y - 1 &&
    inner.x + inner.width <= outer.x + outer.width + 1 &&
    inner.y + inner.height <= outer.y + outer.height + 1
  );
}

test("nests Account › Region › VPC › AZ › Subnet › resource", async ({
  page,
}) => {
  await open(page, "sample");
  await ready(page);
  const chain = [
    `${ARN}:instance/i-web1`,
    `${ARN}:subnet/subnet-pria`,
    "synthetic:az:ap-northeast-2:ap-northeast-2a:vpc-0a1",
    `${ARN}:vpc/vpc-0a1`,
    "synthetic:region:ap-northeast-2",
    "synthetic:account:123456789012",
  ];
  for (let i = 0; i < chain.length - 1; i++) {
    await expect(node(page, chain[i])).toHaveAttribute(
      "data-parent",
      chain[i + 1],
    );
    const [a, b] = await boxes(page, chain[i], chain[i + 1]);
    expect(
      inside(a, b),
      `${chain[i]} ${JSON.stringify(a)} in ${JSON.stringify(b)}`,
    ).toBe(true);
  }
});

test("collapses target groups into labelled lines and expands them", async ({
  page,
}) => {
  await open(page, "sample");
  await ready(page);
  await expect(
    page.getByTestId("edge-label").filter({ hasText: "443 → web-tg:8080" }),
  ).toHaveCount(2);
  await expect(page.locator('[data-type="target_group"]')).toHaveCount(0);
  await page
    .getByTestId(/^tree-arn:aws:elasticloadbalancing.*targetgroup/)
    .locator(".tree-label")
    .click();
  await page.getByRole("button", { name: "Show target group" }).click();
  await ready(page);
  await expect(page.locator('[data-type="target_group"]')).toHaveCount(1);
  await expect(
    page.getByTestId("edge-label").filter({ hasText: "web-tg" }),
  ).toHaveCount(0);
  await page
    .getByRole("button", { name: "Fold target group into the line" })
    .click();
  await expect(page.locator('[data-type="target_group"]')).toHaveCount(0);
});

test("draws derived placement dashed, unresolved badge, attachments toggle", async ({
  page,
}) => {
  await open(page, "sample");
  await ready(page);
  const rds = page.locator('[data-type="rds_instance"]');
  await expect(rds).toHaveAttribute("data-certainty", "derived");
  expect(await rds.evaluate((el) => getComputedStyle(el).borderTopStyle)).toBe(
    "dashed",
  );
  const before = await page.locator(".react-flow__edge").count();
  await page.getByTestId("toggle-attachments").check();
  await expect
    .poll(() => page.locator(".react-flow__edge").count())
    .toBeGreaterThan(before);
  await expect(
    page.getByTestId("edge-label").filter({ hasText: "lb_in_subnet" }),
  ).toHaveCount(2);

  await open(page, golden("T14"));
  await ready(page);
  await expect(
    page.locator('[data-type="rds_instance"] [data-testid="unresolved-badge"]'),
  ).toBeVisible();
});

test("keeps Explorer, Canvas and Detail in sync", async ({ page }) => {
  await open(page, "sample");
  await ready(page);
  const web1 = `${ARN}:instance/i-web1`;
  await page.getByTestId(`tree-${web1}`).locator(".tree-label").click();
  await expect(node(page, web1)).toHaveClass(/is-selected/);
  await expect(page.getByTestId("detail-name")).toHaveText("web1");

  const web2 = `${ARN}:instance/i-web2`;
  await node(page, web2).click();
  await expect(page.getByTestId(`tree-${web2}`)).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await expect(page.getByTestId("detail-name")).toHaveText("web2");

  const sg = `${ARN}:security-group/sg-alb`;
  await page.getByTestId(`tree-${sg}`).locator(".tree-label").click();
  await expect(page.getByTestId("detail-name")).toHaveText("alb-sg");
  await expect(
    page.locator(".resource.is-selected, .container.is-selected"),
  ).toHaveCount(0);

  await page.getByRole("tab", { name: "Table" }).click();
  await page.locator("select").selectOption("rds_instance");
  await page
    .getByTestId(`row-arn:aws:rds:ap-northeast-2:123456789012:db:app-db`)
    .click();
  await expect(page.locator('[data-type="rds_instance"]')).toHaveClass(
    /is-selected/,
  );
});

test("follows derived premises from the Detail panel", async ({ page }) => {
  await open(page, "sample");
  await ready(page);
  await page.locator('[data-type="rds_instance"]').click();
  await page
    .getByTestId("premise-link")
    .filter({ hasText: "db subnet group member" })
    .click();
  await expect(page.getByTestId("detail-name")).toHaveText("Relationship");
  await expect(page.getByTestId("relationship")).toContainText(
    "db subnet group member",
  );

  await page
    .getByTestId(`tree-${ARN}:subnet/subnet-pric`)
    .locator(".tree-label")
    .click();
  await page.getByRole("tab", { name: "Relationships" }).click();
  const derived = page
    .getByTestId("relationship")
    .filter({ hasText: "subnet route table" });
  await derived.locator("summary").click();
  await derived.getByTestId("premise-link").click();
  await expect(page.getByTestId("detail-name")).toHaveText("private-rt");
});

test("shows failed and partial collection with the IAM action (T18)", async ({
  page,
}) => {
  await open(page, golden("T18"));
  await ready(page);
  await page.getByRole("tab", { name: /Coverage/ }).click();
  await expect(page.getByTestId("cell-rds-ap-northeast-2")).toHaveAttribute(
    "data-status",
    "failed",
  );
  await expect(page.getByTestId("cell-elbv2-ap-northeast-2")).toHaveAttribute(
    "data-status",
    "partial",
  );
  await page.getByTestId("cell-rds-ap-northeast-2").click();
  const op = page.getByTestId("op-DescribeDBInstances");
  await expect(op.getByTestId("error-class")).toHaveText("Permission denied");
  await expect(op).toContainText("rds:DescribeDBInstances");
  await expect(op.getByRole("button", { name: "Copy" })).toBeVisible();
  await expect(page.getByTestId("coverage-summary")).toContainText(
    "RDS failed",
  );
});

test("tells network errors and disabled regions apart from permissions", async ({
  page,
}) => {
  await open(page, golden("T41"));
  await ready(page);
  await page.getByRole("tab", { name: /Coverage/ }).click();
  await page.getByTestId("cell-ec2-ap-northeast-2").click();
  await expect(
    page.getByTestId("op-DescribeSecurityGroups").getByTestId("error-class"),
  ).toHaveText("Network error");
  await expect(
    page.getByTestId("op-DescribeVpcEndpoints").getByTestId("error-class"),
  ).toHaveText("Permission denied");

  await open(page, golden("T27"));
  await ready(page);
  await page.getByRole("tab", { name: /Coverage/ }).click();
  await page.getByTestId("cell-ec2-ap-east-1").click();
  await expect(
    page.getByTestId("op-DescribeVpcs").getByTestId("error-class"),
  ).toHaveText("Region disabled");
});

test("lays out a 300-node snapshot within 3 seconds", async ({
  page,
}, info) => {
  const snap = synthetic(3, 15);
  await open(page, {
    name: "synthetic-300.json",
    buffer: Buffer.from(JSON.stringify(snap)),
  });
  await ready(page);
  const ms = Number(await page.evaluate(() => document.body.dataset.layoutMs));
  const drawn = Number(
    await page.evaluate(() => document.body.dataset.layoutNodes),
  );
  expect(drawn).toBeGreaterThanOrEqual(300);
  const line = `layout ${drawn} nodes: ${ms} ms (${process.platform}, ${process.arch})`;
  info.annotations.push({ type: "perf", description: line });
  if (process.env.PERF_LOG) appendFileSync(process.env.PERF_LOG, `${line}\n`);
  expect(ms).toBeLessThan(3000);
});

// SPEC §13-22: a snapshot from a newer schema MINOR loads, and what this Viewer does not know
// is drawn in the unknown style instead of being rejected.
test("draws node types and enum values from a newer MINOR as unknown", async ({
  page,
}) => {
  const doc = JSON.parse(
    readFileSync(
      fileURLToPath(
        new URL("../../examples/sample-snapshot.json", import.meta.url),
      ),
      "utf-8",
    ),
  );
  const leaf = doc.nodes.find(
    (n: { type: string }) => n.type === "ec2_instance",
  );
  leaf.type = "dynamodb_table";
  leaf.properties = { table_class: "STANDARD" };
  doc.relationships[0].certainty = "inferred_by_newer_cli";
  await open(page, {
    name: "newer-minor.json",
    buffer: Buffer.from(JSON.stringify(doc)),
  });
  await ready(page);
  const unknown = page.locator('[data-type="dynamodb_table"]');
  await expect(unknown).toHaveCount(1);
  await expect(unknown).toHaveClass(/is-unknown-type/);
  await expect(unknown).toContainText("Unknown type (dynamodb_table)");
});

test("the legend has a swatch for every subnet fill on the canvas", async ({
  page,
}) => {
  // T06 has a subnet whose default route is a blackhole.
  await open(page, golden("T06"));
  await ready(page);
  const fills = await page
    .locator('.container[data-type="subnet"]')
    .evaluateAll((els) => els.map((e) => getComputedStyle(e).backgroundColor));
  expect(fills.length).toBeGreaterThan(0);
  const swatches = await page
    .getByTestId("legend")
    .locator(".swatch")
    .evaluateAll((els) => els.map((e) => getComputedStyle(e).backgroundColor));
  for (const fill of fills) expect(swatches).toContain(fill);
  await expect(page.getByTestId("legend")).toContainText("blackhole");
});

test("switches the UI to Korean and remembers the choice", async ({ page }) => {
  await open(page, "sample");
  await ready(page);
  await expect(page.getByRole("tab", { name: "Diagram" })).toBeVisible();
  await page.getByTestId("lang-toggle").click();
  await expect(page.getByRole("tab", { name: "다이어그램" })).toBeVisible();
  await expect(page.getByTestId("legend")).toContainText("범례");
  await expect(page.locator("html")).toHaveAttribute("lang", "ko");
  // Resource names come from the snapshot and are never translated.
  const names = await page.locator(".resource-name").allTextContents();
  expect(names.length).toBeGreaterThan(0);

  await page.reload();
  await expect(page.getByTestId("lang-toggle")).toHaveText("English");
  await page.getByTestId("lang-toggle").click();
  await expect(page.getByTestId("lang-toggle")).toHaveText("한국어");
});
