// Diagram export (SPEC §8.9): SVG, PNG and draw.io from the same view + layout the canvas shows,
// so hidden types, collapsed target groups and the attachment toggle carry over.
import type { View, ViewEdge, ViewNode } from "../graph/visible";
import { type Box, type Layout, typeGroups } from "../layout/elk";
import { familyOf, type Family } from "../render/icons";
import type { Translate } from "../i18n";
import { CONTAINER_DEPTH, typeLabel } from "../render/policy";

export interface Placed {
  node: ViewNode;
  abs: Box; // absolute coordinates
  rel: Box; // relative to the drawn parent (ELK output)
  routeClass?: string;
}

/** Layout-only box around resources of one type outside a VPC (PROPOSALS P-002). */
export interface PlacedGroup {
  id: string;
  parent: string;
  label: string;
  abs: Box;
  rel: Box;
}

export interface Scene {
  placed: Placed[];
  groups: PlacedGroup[];
  edges: (ViewEdge & { points: [number, number][] })[];
  width: number;
  height: number;
}

// Light-mode family colours (index.css --fam-*); exports are always light.
const FAMILY_FILL: Record<Family, string> = {
  compute: "#eb6834",
  data: "#1baf7a",
  traffic: "#2a78d6",
  network: "#8a96a3",
};

const FILL: Record<string, string> = {
  public_route: "#e3ebd2",
  nat_egress: "#efe6cf",
  private: "#e4e1ee",
  blackhole: "#f0dad8",
};

export function buildScene(
  view: View,
  layout: Layout,
  routeClassOf: (id: string) => string | undefined,
  includeOverlay: boolean,
  t: Translate = (s) => s,
): Scene {
  const byId = new Map(view.nodes.map((n) => [n.id, n]));
  const absCache = new Map<string, Box>();
  const abs = (id: string): Box => {
    const hit = absCache.get(id);
    if (hit) return hit;
    const rel = layout.get(id)!;
    const parent = byId.get(id)?.parent;
    const p =
      parent && layout.has(parent)
        ? abs(parent)
        : { x: 0, y: 0, width: 0, height: 0 };
    const box = {
      x: p.x + rel.x,
      y: p.y + rel.y,
      width: rel.width,
      height: rel.height,
    };
    absCache.set(id, box);
    return box;
  };
  const placed = view.nodes
    .filter((n) => layout.has(n.id))
    .map((n) => ({
      node: n,
      abs: abs(n.id),
      rel: layout.get(n.id)!,
      routeClass: routeClassOf(n.id),
    }))
    .sort((a, b) => depth(a.node, byId) - depth(b.node, byId));
  const groups = typeGroups(layout)
    .filter((g) => layout.has(g.parent))
    .map((g) => {
      const count = view.nodes.filter(
        (n) => n.parent === g.parent && n.type === g.type,
      ).length;
      const p = abs(g.parent);
      return {
        id: g.id,
        parent: g.parent,
        label: `${typeLabel(g.type, t)} · ${count}`,
        rel: g.box,
        abs: { ...g.box, x: p.x + g.box.x, y: p.y + g.box.y },
      };
    });
  const boxes = new Map(placed.map((p) => [p.node.id, p.abs]));
  const edges = [...view.edges, ...(includeOverlay ? view.overlay : [])]
    .filter((e) => boxes.has(e.source) && boxes.has(e.target))
    .map((e) => {
      const s = boxes.get(e.source)!;
      const t = boxes.get(e.target)!;
      const sx = s.x + s.width;
      const sy = s.y + s.height / 2;
      const tx = t.x;
      const ty = t.y + t.height / 2;
      const mx = (sx + tx) / 2;
      return {
        ...e,
        points: [
          [sx, sy],
          [mx, sy],
          [mx, ty],
          [tx, ty],
        ] as [number, number][],
      };
    });
  const width = Math.max(0, ...placed.map((p) => p.abs.x + p.abs.width));
  const height = Math.max(0, ...placed.map((p) => p.abs.y + p.abs.height));
  return { placed, groups, edges, width, height };
}

function depth(n: ViewNode, byId: Map<string, ViewNode>): number {
  let d = 0;
  for (let cur = n.parent; cur; cur = byId.get(cur)?.parent ?? null) d++;
  return d;
}

export function escapeXml(s: string): string {
  return s
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&apos;");
}

function strokeWidth(n: ViewNode): number {
  if (!n.container) return 1.5;
  const d = CONTAINER_DEPTH[n.type] ?? 4;
  return d === 0 ? 3 : d <= 2 ? 2 : 1;
}

function fill(p: Placed): string {
  if (!p.node.container) return "#ffffff";
  if (p.node.type === "subnet") return FILL[p.routeClass ?? ""] ?? "#e6e8ea";
  if (p.node.type === "vpc") return "#e2e9f0";
  if (p.node.type === "aws_managed_network") return "#ece9e2";
  return "#eef1f4";
}

/** viewBox: [x, y, width, height] in diagram coordinates; defaults to the whole diagram. */
export function toSvg(
  scene: Scene,
  viewBox?: [number, number, number, number],
  t: Translate = (s) => s,
): string {
  const pad = 16;
  const vb = viewBox ?? [
    -pad,
    -pad,
    scene.width + 2 * pad,
    scene.height + 2 * pad,
  ];
  const parts: string[] = [
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${vb.join(" ")}" width="${vb[2]}" height="${vb[3]}" font-family="IBM Plex Sans Condensed, Arial Narrow, sans-serif">`,
    `<rect x="${vb[0]}" y="${vb[1]}" width="${vb[2]}" height="${vb[3]}" fill="#eef1f4"/>`,
  ];
  for (const p of scene.placed) {
    const { x, y, width, height } = p.abs;
    const dash =
      p.node.derived || p.node.forced ? ' stroke-dasharray="6 4"' : "";
    parts.push(
      `<g data-id="${escapeXml(p.node.id)}"><rect x="${x}" y="${y}" width="${width}" height="${height}" fill="${fill(p)}" stroke="#1d2733" stroke-width="${strokeWidth(p.node)}"${dash}/>`,
    );
    const label = escapeXml(p.node.label);
    if (p.node.container) {
      parts.push(
        `<text x="${x + 12}" y="${y + 22}" font-size="14" font-weight="600" fill="#1d2733">${label}</text>`,
      );
    } else {
      const family = familyOf(p.node.type);
      if (family)
        parts.push(
          `<rect x="${x}" y="${y}" width="6" height="${height}" fill="${FAMILY_FILL[family]}"/>`,
        );
      parts.push(
        `<text x="${x + 14}" y="${y + height / 2 - 2}" font-size="13" font-weight="600" fill="#1d2733">${label}</text>`,
        `<text x="${x + 14}" y="${y + height / 2 + 13}" font-size="11" fill="#5b6878">${escapeXml(typeLabel(p.node.type, t))}</text>`,
      );
    }
    if (p.node.unresolved > 0)
      parts.push(
        `<circle cx="${x + width}" cy="${y}" r="9" fill="#a86b12"/><text x="${x + width}" y="${y + 4}" font-size="12" font-weight="700" fill="#fff" text-anchor="middle">?</text>`,
      );
    parts.push("</g>");
  }
  for (const g of scene.groups) {
    const { x, y, width, height } = g.abs;
    parts.push(
      `<g data-id="${escapeXml(g.id)}"><rect x="${x}" y="${y}" width="${width}" height="${height}" fill="none" stroke="#5b6878" stroke-width="1" stroke-dasharray="4 3"/>` +
        `<text x="${x + 12}" y="${y + 20}" font-size="12" font-weight="600" fill="#5b6878">${escapeXml(g.label)}</text></g>`,
    );
  }
  for (const e of scene.edges) {
    const pts = e.points.map(([px, py]) => `${px},${py}`).join(" ");
    const dash = e.derived
      ? ' stroke-dasharray="6 4"'
      : e.attachment
        ? ' stroke-dasharray="1 3"'
        : "";
    parts.push(
      `<polyline points="${pts}" fill="none" stroke="${e.attachment ? "#0e7c86" : "#1d2733"}" stroke-width="1.5"${dash}/>`,
    );
    if (e.label) {
      const [tx, ty] = e.points[e.points.length - 1];
      parts.push(
        `<text x="${tx - 8}" y="${ty - 6}" font-size="11" text-anchor="end" fill="#1d2733" stroke="#eef1f4" stroke-width="4" paint-order="stroke">${escapeXml(e.label)}</text>`,
      );
    }
  }
  parts.push("</svg>");
  return parts.join("\n");
}

export function toDrawio(scene: Scene, t: Translate = (s) => s): string {
  const cellId = new Map(scene.placed.map((p, i) => [p.node.id, `n${i}`]));
  const cells: string[] = ['<mxCell id="0"/>', '<mxCell id="1" parent="0"/>'];
  for (const p of scene.placed) {
    const id = cellId.get(p.node.id)!;
    const parent =
      p.node.parent && cellId.has(p.node.parent)
        ? cellId.get(p.node.parent)!
        : "1";
    const style = [
      "rounded=0",
      "whiteSpace=wrap",
      "html=0",
      `fillColor=${fill(p)}`,
      "strokeColor=#1d2733",
      `strokeWidth=${strokeWidth(p.node)}`,
      p.node.derived || p.node.forced ? "dashed=1" : "dashed=0",
      p.node.container
        ? "container=1;collapsible=0;verticalAlign=top;align=left;spacingLeft=8;fontStyle=1"
        : "align=left;spacingLeft=8",
    ].join(";");
    const value = p.node.container
      ? p.node.label
      : `${p.node.label}\n${typeLabel(p.node.type, t)}`;
    cells.push(
      `<mxCell id="${id}" value="${escapeXml(value)}" style="${style}" vertex="1" parent="${parent}">` +
        `<mxGeometry x="${p.rel.x}" y="${p.rel.y}" width="${p.rel.width}" height="${p.rel.height}" as="geometry"/></mxCell>`,
    );
  }
  scene.groups.forEach((g, i) => {
    const style =
      "rounded=1;whiteSpace=wrap;html=0;fillColor=none;strokeColor=#5b6878;dashed=1;verticalAlign=top;align=left;spacingLeft=8;fontStyle=1;fontColor=#5b6878";
    cells.push(
      `<mxCell id="g${i}" value="${escapeXml(g.label)}" style="${style}" vertex="1" parent="${cellId.get(g.parent) ?? "1"}">` +
        `<mxGeometry x="${g.rel.x}" y="${g.rel.y}" width="${g.rel.width}" height="${g.rel.height}" as="geometry"/></mxCell>`,
    );
  });
  scene.edges.forEach((e, i) => {
    const style = [
      "edgeStyle=orthogonalEdgeStyle",
      "rounded=0",
      "html=0",
      e.derived
        ? "dashed=1"
        : e.attachment
          ? "dashed=1;dashPattern=1 3"
          : "dashed=0",
      `strokeColor=${e.attachment ? "#0e7c86" : "#1d2733"}`,
    ].join(";");
    cells.push(
      `<mxCell id="e${i}" value="${escapeXml(e.label ?? "")}" style="${style}" edge="1" parent="1" source="${cellId.get(e.source)}" target="${cellId.get(e.target)}">` +
        '<mxGeometry relative="1" as="geometry"/></mxCell>',
    );
  });
  return (
    '<mxfile host="infraviz"><diagram name="infraviz" id="infraviz">' +
    `<mxGraphModel dx="0" dy="0" grid="1" gridSize="10" page="0"><root>${cells.join("")}</root></mxGraphModel>` +
    "</diagram></mxfile>\n"
  );
}

export async function svgToPng(
  svg: string,
  width: number,
  height: number,
  scale = 2,
): Promise<Blob> {
  const url = URL.createObjectURL(new Blob([svg], { type: "image/svg+xml" }));
  try {
    const img = new Image();
    img.src = url;
    await img.decode();
    const canvas = document.createElement("canvas");
    canvas.width = Math.ceil(width * scale);
    canvas.height = Math.ceil(height * scale);
    const ctx = canvas.getContext("2d")!;
    ctx.scale(scale, scale);
    ctx.drawImage(img, 0, 0, width, height);
    return await new Promise((resolve, reject) =>
      canvas.toBlob(
        (b) => (b ? resolve(b) : reject(new Error("PNG encoding failed"))),
        "image/png",
      ),
    );
  } finally {
    URL.revokeObjectURL(url);
  }
}

export function download(
  name: string,
  data: Blob | string,
  type = "application/octet-stream",
) {
  const blob = typeof data === "string" ? new Blob([data], { type }) : data;
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
