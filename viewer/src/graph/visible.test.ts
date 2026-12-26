import ELK from "elkjs/lib/elk.bundled.js";
import { describe, expect, it } from "vitest";
import sample from "../../../examples/sample-snapshot.json";
import t16 from "../../../cli/tests/golden/data/T16.json";
import t01 from "../../../cli/tests/golden/data/T01.json";
import { fromElk, toElk, typeGroups } from "../layout/elk";
import type { Snapshot } from "../types/snapshot";
import { buildIndex } from "./model";
import { computeView, type View, type ViewNode } from "./visible";

const opts = {
  scope: null,
  showAttachments: false,
  expandedTargetGroups: new Set<string>(),
};
const idx = (s: unknown) => buildIndex(s as Snapshot);
const R = "arn:aws:ec2:ap-northeast-2:123456789012";

describe("computeView", () => {
  const index = idx(sample);
  const alb = [...index.nodes.values()].find(
    (n) => n.type === "load_balancer",
  )!.id;
  const tg = [...index.nodes.values()].find(
    (n) => n.type === "target_group",
  )!.id;

  it("collapses target groups into LB -> target edges", () => {
    const view = computeView(index, opts);
    expect(view.nodes.some((n) => n.type === "target_group")).toBe(false);
    const fromAlb = view.edges.filter((e) => e.source === alb);
    expect(fromAlb.map((e) => e.label).sort()).toEqual([
      "443 → web-tg:8080",
      "443 → web-tg:8080",
    ]);
    expect(fromAlb.every((e) => e.relIds.length === 2)).toBe(true);
  });

  it("expands a target group into its original two hops", () => {
    const view = computeView(index, {
      ...opts,
      expandedTargetGroups: new Set([tg]),
    });
    expect(view.nodes.some((n) => n.id === tg)).toBe(true);
    expect(
      view.edges.filter((e) => e.source === alb).map((e) => e.target),
    ).toEqual([tg]);
    expect(view.edges.filter((e) => e.source === tg)).toHaveLength(2);
  });

  it("hides SG, RT, NACL and ENI and keeps the containment chain", () => {
    const view = computeView(index, opts);
    const types = new Set(view.nodes.map((n) => n.type));
    for (const t of ["security_group", "route_table", "network_acl", "eni"])
      expect(types.has(t as never)).toBe(false);
    const rds = view.nodes.find((n) => n.type === "rds_instance")!;
    expect(rds.derived).toBe(true);
    const subnet = view.nodes.find((n) => n.id === rds.parent)!;
    expect(subnet.type).toBe("subnet");
    const az = view.nodes.find((n) => n.id === subnet.parent)!;
    expect(az.type).toBe("az");
  });

  it("shows attachment overlay only when toggled", () => {
    expect(computeView(index, opts).overlay).toEqual([]);
    const overlay = computeView(index, {
      ...opts,
      showAttachments: true,
    }).overlay;
    expect(overlay.filter((e) => e.source === alb)).toHaveLength(2);
  });

  it("draws secondary ENI attachments to the other subnet", () => {
    const overlay = computeView(idx(t01), {
      ...opts,
      showAttachments: true,
    }).overlay;
    expect(overlay.map((e) => [e.source, e.target, e.label])).toContainEqual([
      `${R}:instance/i-1`,
      `${R}:subnet/subnet-c`,
      "secondary attachment",
    ]);
  });

  it("maps a hidden task ENI target to its ECS service via running_task_eni_ids", () => {
    const index16 = idx(t16);
    const tgId = [...index16.nodes.values()].find(
      (n) => n.type === "target_group",
    )!.id;
    const view = computeView(index16, {
      ...opts,
      expandedTargetGroups: new Set([tgId]),
    });
    const svc = [...index16.nodes.values()].find((n) => n.name === "api")!.id;
    expect(view.edges.some((e) => e.source === tgId && e.target === svc)).toBe(
      true,
    );
  });

  it("limits the view to a scope subtree", () => {
    const subnet = [...index.nodes.values()].find(
      (n) => n.name === "private-a",
    )!.id;
    const view = computeView(index, { ...opts, scope: subnet });
    expect(view.nodes.find((n) => n.id === subnet)!.parent).toBeNull();
    expect(view.nodes.every((n) => n.id === subnet || n.parent !== null)).toBe(
      true,
    );
    expect(view.nodes.map((n) => n.type).sort()).toEqual([
      "ec2_instance",
      "rds_instance",
      "subnet",
    ]);
  });
});

describe("ELK layout", () => {
  it("nests children inside parents and returns sizes", async () => {
    const view = computeView(buildIndex(sample as unknown as Snapshot), opts);
    const layout = fromElk(await new ELK().layout(toElk(view)));
    for (const n of view.nodes) {
      const box = layout.get(n.id)!;
      expect(box.width).toBeGreaterThan(0);
      if (!n.parent) continue;
      const parent = layout.get(n.parent)!;
      expect(box.x + box.width).toBeLessThanOrEqual(parent.width + 0.5);
      expect(box.y + box.height).toBeLessThanOrEqual(parent.height + 0.5);
    }
  });
});

describe("resources outside VPCs", () => {
  const node = (id: string, type: string, parent: string | null): ViewNode => ({
    id,
    type: type as ViewNode["type"],
    label: id,
    parent,
    container: type === "aws_managed_network",
    derived: false,
    unresolved: 0,
    findings: 0,
  });
  const view: View = {
    nodes: [
      node("managed", "aws_managed_network", null),
      ...Array.from({ length: 12 }, (_, i) =>
        node(`fn-${String(i).padStart(2, "0")}`, "lambda_function", "managed"),
      ),
      ...Array.from({ length: 3 }, (_, i) =>
        node(`bucket-${i}`, "s3_bucket", "managed"),
      ),
    ],
    edges: [],
    overlay: [],
  };

  it("are grouped by type and packed into rows, not one column", async () => {
    const layout = fromElk(await new ELK().layout(toElk(view)));
    const groups = typeGroups(layout);
    expect(groups.map((g) => g.type).sort()).toEqual([
      "lambda_function",
      "s3_bucket",
    ]);
    const container = layout.get("managed")!;
    for (const g of groups) {
      expect(g.parent).toBe("managed");
      expect(g.box.x + g.box.width).toBeLessThanOrEqual(container.width + 0.5);
      expect(g.box.y + g.box.height).toBeLessThanOrEqual(
        container.height + 0.5,
      );
    }
    const fnGroup = groups.find((g) => g.type === "lambda_function")!.box;
    const fns = view.nodes.filter((n) => n.type === "lambda_function");
    // Boxes stay relative to the container and fall inside their group.
    for (const n of fns) {
      const b = layout.get(n.id)!;
      expect(b.x).toBeGreaterThanOrEqual(fnGroup.x - 0.5);
      expect(b.y).toBeGreaterThanOrEqual(fnGroup.y - 0.5);
      expect(b.x + b.width).toBeLessThanOrEqual(
        fnGroup.x + fnGroup.width + 0.5,
      );
      expect(b.y + b.height).toBeLessThanOrEqual(
        fnGroup.y + fnGroup.height + 0.5,
      );
    }
    expect(new Set(fns.map((n) => layout.get(n.id)!.x)).size).toBeGreaterThan(
      1,
    );
  });
});
