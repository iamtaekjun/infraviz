// Phase 1c viewer checks: redacted and trimmed snapshots, exports (SPEC §8.9, §9.4, §5.4).
import { expect, test, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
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
  // "ready" means the layout arrived; React Flow paints the nodes on the next render.
  await expect(page.locator(".react-flow__node").first()).toBeVisible();
}

function v4(cidr: string): [number, number] {
  const [ip, len] = cidr.split("/");
  const n = ip.split(".").reduce((acc, o) => acc * 256 + Number(o), 0);
  const size = 2 ** (32 - Number(len ?? 32));
  return [n, n + size - 1];
}

test("renders a strict snapshot with subnets inside the remapped VPC block", async ({
  page,
}) => {
  await open(page, golden("sample-strict"));
  await expect(page.getByTestId("badge-redaction")).toHaveText(
    "Redacted: strict",
  );
  const doc = JSON.parse(readFileSync(golden("sample-strict"), "utf8"));
  const vpc = doc.nodes.find((n: { type: string }) => n.type === "vpc");
  const [lo, hi] = v4(vpc.properties.cidr_ipv4_blocks[0]);
  const subnets = doc.nodes.filter(
    (n: { type: string }) => n.type === "subnet",
  );
  expect(subnets.length).toBe(4);
  for (const s of subnets) {
    const [a, b] = v4(s.properties.cidr_ipv4);
    expect(a >= lo && b <= hi).toBe(true);
    const el = page.getByTestId(`node-${s.id}`);
    await expect(el).toHaveAttribute("data-parent", s.containment.parent);
    await expect(el).toContainText(s.properties.cidr_ipv4);
    const inside = await page.evaluate(
      ([sub, vpcId]) => {
        const r = document
          .querySelector(`[data-testid="node-${sub}"]`)!
          .getBoundingClientRect();
        const o = document
          .querySelector(`[data-testid="node-${vpcId}"]`)!
          .getBoundingClientRect();
        return (
          r.left >= o.left &&
          r.right <= o.right &&
          r.top >= o.top &&
          r.bottom <= o.bottom
        );
      },
      [s.id, vpc.id],
    );
    expect(inside).toBe(true);
  }
  await expect(page.locator("body")).not.toContainText("123456789012");
});

test("marks trimmed snapshots and draws out-of-scope stubs", async ({
  page,
}) => {
  await open(page, golden("sample-trimmed"));
  await expect(page.getByTestId("badge-trimmed")).toBeVisible();
  const stub = page.locator(".resource.is-stub");
  await expect(stub).toHaveCount(1);
  await expect(stub).toContainText("other-web");
  await expect(stub).toContainText("Outside the trimmed scope");
});

async function openMenu(page: Page) {
  const menu = page.getByTestId("export-menu");
  if (!(await menu.evaluate((el) => (el as HTMLDetailsElement).open)))
    await menu.locator("summary").click();
}

async function exportFile(page: Page, label: string) {
  await openMenu(page);
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: label }).click(),
  ]);
  return {
    name: download.suggestedFilename(),
    text: readFileSync(await download.path(), "utf8"),
    download,
  };
}

test("exports draw.io with nested containers that follow the drawn view", async ({
  page,
}) => {
  await open(page, "sample");
  const expected = Number(
    await page.evaluate(() => document.body.dataset.layoutNodes),
  );
  await expect(page.locator(".react-flow__node")).toHaveCount(expected);
  const drawn = expected;
  const { name, text } = await exportFile(page, "draw.io file");
  expect(name).toMatch(/\.drawio$/);
  const check = await page.evaluate((xml) => {
    const doc = new DOMParser().parseFromString(xml, "application/xml");
    if (doc.querySelector("parsererror")) return { error: "not well-formed" };
    const cells = [...doc.querySelectorAll("mxCell")];
    const vertices = cells.filter((c) => c.getAttribute("vertex") === "1");
    const ids = new Set(cells.map((c) => c.getAttribute("id")));
    const geometry = (c: Element) => {
      const g = c.querySelector("mxGeometry")!;
      return ["x", "y", "width", "height"].map((k) =>
        Number(g.getAttribute(k)),
      );
    };
    const byId = new Map(cells.map((c) => [c.getAttribute("id"), c]));
    const outside = vertices.filter((v) => {
      const parent = byId.get(v.getAttribute("parent"));
      if (!parent || parent.getAttribute("vertex") !== "1") return false;
      const [x, y, w, h] = geometry(v);
      const [, , pw, ph] = geometry(parent);
      return x < 0 || y < 0 || x + w > pw + 0.5 || y + h > ph + 0.5;
    });
    const edges = cells.filter((c) => c.getAttribute("edge") === "1");
    return {
      vertices: vertices.length,
      containers: vertices.filter((v) =>
        (v.getAttribute("style") ?? "").includes("container=1"),
      ).length,
      danglingParents: vertices.filter(
        (v) => !ids.has(v.getAttribute("parent")),
      ).length,
      danglingEdges: edges.filter(
        (e) =>
          !ids.has(e.getAttribute("source")) ||
          !ids.has(e.getAttribute("target")),
      ).length,
      edges: edges.length,
      dashed: vertices.filter(
        (v) =>
          !v.getAttribute("id")!.startsWith("g") &&
          (v.getAttribute("style") ?? "").includes("dashed=1"),
      ).length,
      groups: vertices
        .filter((v) => v.getAttribute("id")!.startsWith("g"))
        .map((v) => v.getAttribute("value")),
      outside: outside.length,
    };
  }, text);
  expect(check).toMatchObject({
    vertices: drawn,
    danglingParents: 0,
    danglingEdges: 0,
    outside: 0,
  });
  expect(check.containers).toBeGreaterThanOrEqual(8); // account, region, 2 nets, 2 AZs, 4 subnets
  expect(check.edges).toBe(2); // two collapsed LB → instance lines
  expect(check.dashed).toBe(1); // RDS placement is derived
  // Resources outside the VPC are boxed by type, as on the canvas (PROPOSALS P-002).
  const labels = await page.locator(".type-group-label").allTextContents();
  expect(labels.length).toBeGreaterThan(0);
  expect([...check.groups].sort()).toEqual([...labels].sort());
  expect(text).not.toContain('web-tg"');
});

test("exports reflect the attachments toggle and SVG/PNG are valid", async ({
  page,
}) => {
  await open(page, "sample");
  await page.getByTestId("toggle-attachments").check();
  const { text } = await exportFile(page, "draw.io file");
  const edgeCount = (text.match(/edge="1"/g) ?? []).length;
  expect(edgeCount).toBeGreaterThan(2);

  const svg = await exportFile(page, "SVG, whole diagram");
  const ok = await page.evaluate(
    (s) =>
      !new DOMParser()
        .parseFromString(s, "image/svg+xml")
        .querySelector("parsererror"),
    svg.text,
  );
  expect(ok).toBe(true);
  expect(svg.text).toContain("web1");

  await openMenu(page);
  for (const label of ["PNG, whole diagram", "PNG, current view"]) {
    const [dl] = await Promise.all([
      page.waitForEvent("download"),
      page.getByRole("button", { name: label }).click(),
    ]);
    const bytes = readFileSync(await dl.path());
    expect(bytes.subarray(1, 4).toString()).toBe("PNG");
    expect(bytes.length).toBeGreaterThan(2000);
  }
});
