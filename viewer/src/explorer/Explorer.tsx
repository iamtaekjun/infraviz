// Infrastructure Explorer (SPEC §8.4): containment tree and per-type table, both virtualized.
import { useVirtualizer } from "@tanstack/react-virtual";
import { useMemo, useRef, useState } from "react";
import { selectedNodeId, useViewer } from "../app/state";
import {
  type AnyNode,
  type SnapshotIndex,
  ancestors,
  shortId,
} from "../graph/model";
import { type Translate, useT } from "../i18n";
import { TypeGlyph } from "../render/icons";
import { policyOf, typeLabel } from "../render/policy";
import type { NodeType } from "../types/snapshot";

const SCOPABLE: NodeType[] = [
  "region",
  "vpc",
  "az",
  "subnet",
  "aws_managed_network",
];

export function Explorer() {
  const t = useT();
  const [mode, setMode] = useState<"tree" | "table">("tree");
  return (
    <aside className="explorer" aria-label={t("Explorer")}>
      <div className="pane-head">
        <div
          className="segmented"
          role="tablist"
          aria-label={t("Explorer mode")}
        >
          <button
            role="tab"
            aria-selected={mode === "tree"}
            onClick={() => setMode("tree")}
          >
            {t("Tree")}
          </button>
          <button
            role="tab"
            aria-selected={mode === "table"}
            onClick={() => setMode("table")}
          >
            {t("Table")}
          </button>
        </div>
      </div>
      {mode === "tree" ? <Tree /> : <Table />}
    </aside>
  );
}

// ------------------------------------------------------------------ tree

interface Row {
  id: string;
  depth: number;
  hasChildren: boolean;
}

function countResources(
  index: SnapshotIndex,
  id: string,
  memo: Map<string, number>,
): number {
  const cached = memo.get(id);
  if (cached !== undefined) return cached;
  let total = 0;
  for (const c of index.children.get(id) ?? []) {
    const n = index.nodes.get(c)!;
    total +=
      (policyOf(n.type).container ? 0 : 1) + countResources(index, c, memo);
  }
  memo.set(id, total);
  return total;
}

function Tree() {
  const t = useT();
  const { state, dispatch } = useViewer();
  const { index, selection, scope } = state;
  const selected = selectedNodeId(selection);
  const [collapsed, setCollapsed] = useState<Set<string>>(() => new Set());
  const counts = useMemo(() => new Map<string, number>(), [index]);

  // Expand the path to whatever gets selected elsewhere (Canvas → Explorer sync).
  const forcedOpen = useMemo(
    () => new Set(selected ? ancestors(index, selected) : []),
    [index, selected],
  );

  const rows = useMemo(() => {
    const out: Row[] = [];
    const walk = (id: string, depth: number) => {
      const kids = index.children.get(id) ?? [];
      out.push({ id, depth, hasChildren: kids.length > 0 });
      if (collapsed.has(id) && !forcedOpen.has(id)) return;
      for (const k of kids) walk(k, depth + 1);
    };
    for (const r of index.roots) walk(r, 0);
    return out;
  }, [index, collapsed, forcedOpen]);

  const parentRef = useRef<HTMLDivElement>(null);
  const virtualizer = useVirtualizer({
    count: rows.length,
    getScrollElement: () => parentRef.current,
    estimateSize: () => 30,
    overscan: 12,
  });

  const toggle = (id: string) =>
    setCollapsed((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  return (
    <div
      className="tree"
      ref={parentRef}
      role="tree"
      aria-label={t("Containment tree")}
    >
      <div style={{ height: virtualizer.getTotalSize(), position: "relative" }}>
        {virtualizer.getVirtualItems().map((item) => {
          const row = rows[item.index];
          const n = index.nodes.get(row.id)!;
          const open =
            row.hasChildren &&
            (!collapsed.has(row.id) || forcedOpen.has(row.id));
          const findings = index.findingsByResource.get(row.id)?.length ?? 0;
          const container = policyOf(n.type).container;
          return (
            <div
              key={row.id}
              role="treeitem"
              aria-selected={row.id === selected}
              aria-expanded={row.hasChildren ? open : undefined}
              aria-level={row.depth + 1}
              className={`tree-row${row.id === selected ? " is-selected" : ""}${policyOf(n.type).visibility === "hidden" ? " is-hidden-type" : ""}`}
              data-testid={`tree-${row.id}`}
              style={{
                position: "absolute",
                top: 0,
                transform: `translateY(${item.start}px)`,
                paddingLeft: 8 + row.depth * 14,
              }}
            >
              <button
                className="twisty"
                aria-label={open ? t("Collapse") : t("Expand")}
                disabled={!row.hasChildren}
                onClick={() => toggle(row.id)}
              >
                {row.hasChildren ? (open ? "▾" : "▸") : ""}
              </button>
              <button
                className="tree-label"
                onClick={() =>
                  dispatch({
                    type: "select",
                    selection: { kind: "node", id: row.id },
                  })
                }
                title={`${typeLabel(n.type, t)}: ${n.id}`}
              >
                {!container && <TypeGlyph type={n.type} size={16} />}
                <span className="tree-name">{n.name}</span>
              </button>
              {container && (
                <span className="count" title={t("Resources inside")}>
                  {countResources(index, row.id, counts)}
                </span>
              )}
              {findings > 0 && (
                <span className="count is-finding" title={t("Findings")}>
                  {findings}
                </span>
              )}
              {SCOPABLE.includes(n.type) && (
                <button
                  className={`scope-button${scope === row.id ? " is-active" : ""}`}
                  onClick={() =>
                    dispatch({
                      type: "scope",
                      scope: scope === row.id ? null : row.id,
                    })
                  }
                  title={
                    scope === row.id
                      ? t("Draw everything")
                      : t("Draw only this scope")
                  }
                >
                  {scope === row.id ? t("Drawing") : t("Draw")}
                </button>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

// ------------------------------------------------------------------ table

const TABLE_TYPES: NodeType[] = [
  "ec2_instance",
  "load_balancer",
  "target_group",
  "rds_instance",
  "ecs_service",
  "lambda_function",
  "s3_bucket",
  "subnet",
  "vpc",
  "security_group",
  "eni",
  "route_table",
  "network_acl",
  "nat_gateway",
  "internet_gateway",
  "vpc_endpoint",
  "external_target",
];

function container(index: SnapshotIndex, id: string, type: NodeType): string {
  const hit = ancestors(index, id).find(
    (a) => index.nodes.get(a)?.type === type,
  );
  return hit ? (index.nodes.get(hit)?.name ?? "") : "";
}

function keyProps(n: AnyNode, t: Translate): string {
  switch (n.type) {
    case "ec2_instance":
      return `${n.properties.instance_type}, ${n.properties.state}`;
    case "load_balancer":
      return `${n.properties.lb_type}, ${n.properties.scheme}`;
    case "rds_instance":
      return `${n.properties.engine}, ${n.properties.publicly_accessible ? t("publicly accessible") : t("private")}`;
    case "subnet":
      return n.properties.cidr_ipv4 ?? n.properties.cidr_ipv6?.join(", ") ?? "";
    case "target_group":
      return `${n.properties.target_type}, ${t("{n} targets", { n: n.properties.targets?.length ?? 0 })}`;
    case "eni":
      return n.properties.private_ipv4s?.join(", ") ?? "";
    default:
      return "";
  }
}

type SortKey =
  "name" | "id" | "region" | "vpc" | "subnet" | "props" | "findings";

function Table() {
  const t = useT();
  const { state, dispatch } = useViewer();
  const { index, selection } = state;
  const selected = selectedNodeId(selection);
  const present = TABLE_TYPES.filter((tt) =>
    [...index.nodes.values()].some((n) => n.type === tt),
  );
  const [type, setType] = useState<NodeType>(present[0] ?? "vpc");
  const [filter, setFilter] = useState("");
  const [sort, setSort] = useState<{ key: SortKey; desc: boolean }>({
    key: "name",
    desc: false,
  });

  const rows = useMemo(() => {
    const q = filter.trim().toLowerCase();
    const list = [...index.nodes.values()]
      .filter((n) => n.type === type)
      .map((n) => ({
        n,
        name: n.name,
        id: shortId(n.id),
        region: n.region ?? "",
        vpc: container(index, n.id, "vpc"),
        subnet: container(index, n.id, "subnet"),
        props: keyProps(n, t),
        findings: index.findingsByResource.get(n.id)?.length ?? 0,
        tags: Object.entries(n.tags ?? {})
          .map(([k, v]) => `${k}=${v}`)
          .join(" "),
      }))
      .filter((r) =>
        !q
          ? true
          : [r.name, r.id, r.vpc, r.subnet, r.props, r.tags]
              .join(" ")
              .toLowerCase()
              .includes(q),
      );
    list.sort((a, b) => {
      const av = a[sort.key];
      const bv = b[sort.key];
      const c =
        typeof av === "number"
          ? av - (bv as number)
          : String(av).localeCompare(String(bv));
      return sort.desc ? -c : c;
    });
    return list;
  }, [index, type, filter, sort, t]);

  const parentRef = useRef<HTMLDivElement>(null);
  const virtualizer = useVirtualizer({
    count: rows.length,
    getScrollElement: () => parentRef.current,
    estimateSize: () => 32,
    overscan: 12,
  });
  const columns: [SortKey, string][] = [
    ["name", t("Name")],
    ["id", t("ID")],
    ["vpc", t("VPC")],
    ["subnet", t("Subnet")],
    ["props", t("Details")],
    ["findings", t("Findings")],
  ];

  return (
    <div className="table-mode">
      <div className="table-controls">
        <label>
          <span className="visually-hidden">{t("Resource type")}</span>
          <select
            value={type}
            onChange={(e) => setType(e.target.value as NodeType)}
          >
            {present.map((rt) => (
              <option key={rt} value={rt}>
                {typeLabel(rt, t)}
              </option>
            ))}
          </select>
        </label>
        <input
          type="search"
          placeholder={t("Filter by name, ID, tag")}
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
          aria-label={t("Filter rows")}
        />
      </div>
      <div className="table-head" role="row">
        {columns.map(([key, label]) => (
          <button
            key={key}
            role="columnheader"
            aria-sort={
              sort.key === key
                ? sort.desc
                  ? "descending"
                  : "ascending"
                : "none"
            }
            onClick={() =>
              setSort((s) => ({ key, desc: s.key === key ? !s.desc : false }))
            }
          >
            {label}
          </button>
        ))}
      </div>
      <div
        className="table-body"
        ref={parentRef}
        role="grid"
        aria-rowcount={rows.length}
      >
        <div
          style={{ height: virtualizer.getTotalSize(), position: "relative" }}
        >
          {virtualizer.getVirtualItems().map((item) => {
            const r = rows[item.index];
            return (
              <div
                key={r.n.id}
                role="row"
                className={`table-row${r.n.id === selected ? " is-selected" : ""}`}
                style={{
                  position: "absolute",
                  top: 0,
                  transform: `translateY(${item.start}px)`,
                }}
                onClick={() =>
                  dispatch({
                    type: "select",
                    selection: { kind: "node", id: r.n.id },
                  })
                }
                data-testid={`row-${r.n.id}`}
              >
                <span role="gridcell">{r.name}</span>
                <span role="gridcell" className="mono">
                  {r.id}
                </span>
                <span role="gridcell">{r.vpc}</span>
                <span role="gridcell">{r.subnet}</span>
                <span role="gridcell">{r.props}</span>
                <span role="gridcell">{r.findings || ""}</span>
              </div>
            );
          })}
        </div>
      </div>
      <p className="table-foot">
        {t("{n} rows", { n: rows.length.toLocaleString() })}
      </p>
    </div>
  );
}
