// Diagram canvas (SPEC §8.3). Layout comes from ELK; React Flow only pans, zooms and selects.
import {
  BaseEdge,
  EdgeLabelRenderer,
  Handle,
  Position,
  ReactFlow,
  Panel,
  ReactFlowProvider,
  getSmoothStepPath,
  useReactFlow,
  type Edge,
  type EdgeProps,
  type Node,
  type NodeProps,
} from "@xyflow/react";
import "@xyflow/react/dist/base.css";
import { useEffect, useMemo, useState } from "react";
import { selectedNodeId, useViewer } from "../app/state";
import { computeView, type ViewEdge, type ViewNode } from "../graph/visible";
import { nodeStatus, visibleChanges, type DiffStatus } from "../graph/diff";
import { pathIndex, pathNodes, ports } from "../graph/paths";
import { type Layout, typeGroups } from "../layout/elk";
import { layoutView } from "../layout/run";
import {
  buildScene,
  download,
  svgToPng,
  toDrawio,
  toSvg,
} from "../export/export";
import { FAMILY_LABEL, TypeGlyph, type Family } from "../render/icons";
import {
  AUTO_LAYOUT_LIMIT,
  CONTAINER_DEPTH,
  isKnownType,
  policyOf,
  typeLabel,
} from "../render/policy";
import { useT } from "../i18n";

type NodeData = ViewNode & {
  selected: boolean;
  routeClass?: string;
  detail?: string;
  stub?: boolean;
  onPath?: boolean;
  diff?: DiffStatus;
};
type FlowNode = Node<NodeData>;
type FlowEdge = Edge<ViewEdge & { selected: boolean }>;

const reducedMotion = () =>
  window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

function ContainerNode({ data }: NodeProps<FlowNode>) {
  const depth = CONTAINER_DEPTH[data.type] ?? 4;
  return (
    <div
      className={`container depth-${depth}${data.selected ? " is-selected" : ""}${data.derived ? " is-derived" : ""}${data.onPath ? " is-on-path" : ""}${data.diff ? ` is-diff-${data.diff}` : ""}`}
      data-testid={`node-${data.id}`}
      data-type={data.type}
      data-parent={data.parent ?? ""}
      data-route={data.routeClass}
    >
      <Handle type="target" position={Position.Left} className="handle" />
      <div className="container-label">
        <span className="container-name">{data.label}</span>
        {data.detail && <span className="container-detail">{data.detail}</span>}
        {data.unresolved > 0 && <Badge count={data.unresolved} />}
      </div>
      <Handle type="source" position={Position.Right} className="handle" />
    </div>
  );
}

function ResourceNode({ data }: NodeProps<FlowNode>) {
  const t = useT();
  return (
    <div
      className={`resource${data.selected ? " is-selected" : ""}${data.derived ? " is-derived" : ""}${policyOf(data.type).small ? " is-small" : ""}${data.stub ? " is-stub" : ""}${isKnownType(data.type) ? "" : " is-unknown-type"}${data.onPath ? " is-on-path" : ""}${data.diff ? ` is-diff-${data.diff}` : ""}`}
      data-testid={`node-${data.id}`}
      data-type={data.type}
      data-parent={data.parent ?? ""}
      data-certainty={data.derived ? "derived" : "confirmed"}
      title={
        data.derived
          ? t("Placement derived from other facts (dashed)")
          : undefined
      }
    >
      <Handle type="target" position={Position.Left} className="handle" />
      <TypeGlyph type={data.type} size={policyOf(data.type).small ? 20 : 28} />
      <span className="resource-text">
        <span className="resource-name">{data.label}</span>
        <span className="resource-type">
          {data.ghost
            ? t("Removed")
            : data.stub
              ? t("Outside the trimmed scope")
              : typeLabel(data.type, t)}
        </span>
      </span>
      {data.unresolved > 0 && <Badge count={data.unresolved} />}
      <Handle type="source" position={Position.Right} className="handle" />
    </div>
  );
}

/** Layout-only box around resources of one type outside a VPC (PROPOSALS P-002). */
function TypeGroupNode({ data }: NodeProps<FlowNode>) {
  return (
    <div className="type-group" data-testid={`type-group-${data.type}`}>
      <span className="type-group-label">{data.label}</span>
    </div>
  );
}

function InternetNode() {
  const t = useT();
  return (
    <div className="internet-node" data-testid="internet-node">
      <Handle type="source" position={Position.Right} className="handle" />
      {t("Internet")}
    </div>
  );
}

function Badge({ count }: { count: number }) {
  const t = useT();
  return (
    <span
      className="unresolved-badge"
      data-testid="unresolved-badge"
      title={t("{count} unresolved: see Data quality", { count })}
    >
      ?
    </span>
  );
}

function TrafficEdge(props: EdgeProps<FlowEdge>) {
  const {
    sourceX,
    sourceY,
    targetX,
    targetY,
    sourcePosition,
    targetPosition,
    data,
  } = props;
  const [path] = getSmoothStepPath({
    sourceX,
    sourceY,
    targetX,
    targetY,
    sourcePosition,
    targetPosition,
    borderRadius: 6,
  });
  const cls = [
    "edge",
    data?.attachment ? "edge-attachment" : "edge-traffic",
    data?.derived ? "is-derived" : "",
    data?.selected ? "is-selected" : "",
  ].join(" ");
  return (
    <>
      <BaseEdge
        id={props.id}
        path={path}
        className={cls}
        interactionWidth={14}
      />
      {data?.label && (
        <EdgeLabelRenderer>
          <div
            className={`edge-label${data.attachment ? " is-attachment" : ""}`}
            // Anchored just before the target: edges from one LB share their first segment,
            // so midpoint labels would sit on top of each other.
            style={{
              transform: `translate(-100%, -100%) translate(${targetX - 10}px, ${targetY - 4}px)`,
            }}
            data-testid="edge-label"
            data-derived={data.derived ? "true" : "false"}
          >
            {data.label}
          </div>
        </EdgeLabelRenderer>
      )}
    </>
  );
}

const nodeTypes = {
  container: ContainerNode,
  resource: ResourceNode,
  internet: InternetNode,
  typegroup: TypeGroupNode,
};
const INTERNET = "viewer:internet"; // display only; not a snapshot node
const edgeTypes = { traffic: TrafficEdge };

function depthOf(n: ViewNode, byId: Map<string, ViewNode>): number {
  let d = 0;
  let cur = n.parent;
  while (cur) {
    d++;
    cur = byId.get(cur)?.parent ?? null;
  }
  return d;
}

function CanvasInner() {
  const t = useT();
  const { state, dispatch } = useViewer();
  const { index, scope, showAttachments, expandedTargetGroups, selection } =
    state;
  const diffMode = state.tab === "diff" && state.diff !== null;
  const overlay = useMemo(
    () =>
      diffMode && state.diff
        ? nodeStatus(index, visibleChanges(state.diff, state.showVolatile))
        : { status: new Map<string, DiffStatus>(), ghosts: [] },
    [diffMode, state.diff, state.showVolatile, index],
  );
  const view = useMemo(
    () =>
      computeView(index, {
        scope,
        showAttachments,
        expandedTargetGroups,
        ghosts: overlay.ghosts,
      }),
    [index, scope, showAttachments, expandedTargetGroups, overlay],
  );
  const tooLarge = scope === null && view.nodes.length > AUTO_LAYOUT_LIMIT;
  const [layout, setLayout] = useState<{ layout: Layout; key: string } | null>(
    null,
  );
  const layoutKey = `${scope}|${[...expandedTargetGroups].sort().join(",")}|${overlay.ghosts
    .map((g) => g.id)
    .join(",")}`;

  useEffect(() => {
    if (tooLarge) return;
    let cancelled = false;
    document.body.dataset.layout = "running";
    layoutView({ ...view, overlay: [] }).then(({ layout: result, ms }) => {
      if (cancelled) return;
      setLayout({ layout: result, key: layoutKey });
      document.body.dataset.layout = "ready";
      document.body.dataset.layoutMs = String(ms);
      // Type groups outside VPCs are drawn boxes too (PROPOSALS P-002).
      document.body.dataset.layoutNodes = String(
        view.nodes.length + typeGroups(result).length,
      );
    });
    return () => {
      cancelled = true;
    };
    // overlay edges never affect layout (SPEC §8.3), so showAttachments is not a dependency
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [layoutKey, tooLarge, index]);

  const selectedId = selectedNodeId(selection);
  const selectedPath =
    selection?.kind === "path"
      ? pathIndex(index.snap).get(selection.id)
      : undefined;
  const onPath = useMemo(
    () =>
      selectedPath && layout
        ? pathNodes(index, selectedPath, new Set(layout.layout.keys()))
        : ([] as string[]),
    [selectedPath, layout, index],
  );
  const selectedRels = new Set(
    selection?.kind === "edge" ? selection.relIds : [],
  );

  const nodes: FlowNode[] = useMemo(() => {
    if (!layout) return [];
    const byId = new Map(view.nodes.map((n) => [n.id, n]));
    const drawn: FlowNode[] = view.nodes
      .filter((n) => layout.layout.has(n.id))
      .sort((a, b) => depthOf(a, byId) - depthOf(b, byId))
      .map((n) => {
        const box = layout.layout.get(n.id)!;
        const raw = index.nodes.get(n.id);
        const routeClass =
          raw?.type === "subnet"
            ? raw.properties.routing_summary?.classification.ipv4
            : undefined;
        const detail =
          raw?.type === "subnet"
            ? (raw.properties.cidr_ipv4 ?? raw.properties.cidr_ipv6?.[0] ?? "")
            : raw?.type === "vpc"
              ? (raw.properties.cidr_ipv4_blocks?.join(", ") ?? "")
              : undefined;
        return {
          id: n.id,
          type: n.container ? "container" : "resource",
          position: { x: box.x, y: box.y },
          parentId: n.parent ?? undefined,
          style: { width: box.width, height: box.height },
          width: box.width,
          height: box.height,
          draggable: false,
          connectable: false,
          zIndex: n.container ? 0 : 10,
          data: {
            ...n,
            onPath: onPath.includes(n.id) || undefined,
            selected: n.id === selectedId,
            routeClass,
            detail,
            stub: raw?.out_of_scope || undefined,
            diff: overlay.status.get(n.id),
          },
        };
      });
    const groups = typeGroups(layout.layout);
    if (groups.length === 0) return drawn;
    // A group goes right after its container: React Flow wants parents before children.
    const out: FlowNode[] = [];
    for (const node of drawn) {
      out.push(node);
      for (const g of groups.filter((g) => g.parent === node.id)) {
        const count = view.nodes.filter(
          (n) => n.parent === g.parent && n.type === g.type,
        ).length;
        out.push({
          id: g.id,
          type: "typegroup",
          position: { x: g.box.x, y: g.box.y },
          parentId: g.parent,
          style: { width: g.box.width, height: g.box.height },
          width: g.box.width,
          height: g.box.height,
          draggable: false,
          connectable: false,
          selectable: false,
          zIndex: 1,
          data: {
            id: g.id,
            type: g.type as NodeData["type"],
            label: `${typeLabel(g.type, t)} · ${count}`,
            parent: g.parent,
            container: false,
            derived: false,
            unresolved: 0,
            findings: 0,
            selected: false,
          },
        });
      }
    }
    return out;
  }, [layout, view.nodes, index, selectedId, onPath, overlay, t]);

  // The internet is not a node of the snapshot; it is drawn only while a path is selected.
  const withInternet: FlowNode[] = useMemo(() => {
    if (!layout || !selectedPath || onPath.length === 0) return nodes;
    const byId = new Map(view.nodes.map((n) => [n.id, n]));
    const absY = (id: string): number => {
      const parent = byId.get(id)?.parent;
      return (layout.layout.get(id)?.y ?? 0) + (parent ? absY(parent) : 0);
    };
    const left = Math.min(
      ...view.nodes
        .filter((n) => !n.parent)
        .map((n) => layout.layout.get(n.id)?.x ?? 0),
    );
    const internet: FlowNode = {
      id: INTERNET,
      type: "internet",
      position: { x: left - 220, y: absY(onPath[0]) },
      draggable: false,
      selectable: false,
      zIndex: 30,
      data: {
        id: INTERNET,
        type: "internet",
        label: "Internet",
        parent: null,
        container: false,
        derived: false,
        unresolved: 0,
        findings: 0,
        selected: false,
      },
    };
    return [...nodes, internet];
  }, [nodes, layout, selectedPath, onPath, view.nodes]);

  const drawnIds = useMemo(
    () => new Set(withInternet.map((n) => n.id)),
    [withInternet],
  );
  const edges: FlowEdge[] = useMemo(() => {
    const base: FlowEdge[] = [
      ...view.edges,
      ...(showAttachments ? view.overlay : []),
    ]
      .filter((e) => drawnIds.has(e.source) && drawnIds.has(e.target))
      .map((e) => ({
        id: e.id,
        source: e.source,
        target: e.target,
        type: "traffic",
        zIndex: 20,
        data: {
          ...e,
          selected:
            e.relIds.some((r) => selectedRels.has(r)) ||
            (onPath.includes(e.source) && onPath.includes(e.target)),
        },
      }));
    if (!selectedPath || !drawnIds.has(INTERNET)) return base;
    const entry: ViewEdge = {
      id: "viewer:internet-edge",
      source: INTERNET,
      target: onPath[0],
      label: `${selectedPath.protocol.toUpperCase()} ${ports(selectedPath)}`,
      derived: false,
      relIds: [],
      attachment: false,
    };
    return [
      ...base,
      {
        id: entry.id,
        source: INTERNET,
        target: onPath[0],
        type: "traffic",
        zIndex: 25,
        data: { ...entry, selected: true },
      },
    ];
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [view.edges, view.overlay, showAttachments, selection, drawnIds, onPath]);

  const flow = useReactFlow();
  useEffect(() => {
    if (!selectedPath || onPath.length === 0) return;
    void flow.fitView({
      nodes: [...onPath, INTERNET].map((id) => ({ id })),
      duration: reducedMotion() ? 0 : 280,
      maxZoom: 1.1,
      padding: 0.25,
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedPath?.id, layout]);

  useEffect(() => {
    if (!selectedId || !nodes.some((n) => n.id === selectedId)) return;
    void flow.fitView({
      nodes: [{ id: selectedId }],
      duration: reducedMotion() ? 0 : 280,
      maxZoom: 1.1,
      padding: 0.6,
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedId, layout]);

  if (tooLarge) {
    return (
      <div className="canvas-message" role="status">
        <p>
          {t(
            "This snapshot has {count} drawable resources. Drawing all of them at once is slow and hard to read.",
            { count: view.nodes.length.toLocaleString() },
          )}
        </p>
        <p>
          {t(
            "Choose a VPC or subnet in the Explorer and select “Draw this scope”.",
          )}
        </p>
      </div>
    );
  }

  return (
    <ReactFlow
      nodes={withInternet}
      edges={edges}
      nodeTypes={nodeTypes}
      edgeTypes={edgeTypes}
      fitView
      minZoom={0.1}
      nodesDraggable={false}
      nodesConnectable={false}
      elementsSelectable={false}
      onNodeClick={(_, node) => {
        if (node.type === "typegroup") return;
        dispatch({ type: "select", selection: { kind: "node", id: node.id } });
      }}
      onEdgeClick={(_, edge) =>
        dispatch({
          type: "select",
          selection: { kind: "edge", relIds: edge.data?.relIds ?? [] },
        })
      }
      onPaneClick={() => dispatch({ type: "select", selection: null })}
      proOptions={{ hideAttribution: true }}
    >
      <Panel position="bottom-left">
        <Legend />
      </Panel>
      <Panel position="top-right">
        <ExportMenu
          scene={() =>
            layout &&
            buildScene(
              view,
              layout.layout,
              (id) => {
                const raw = index.nodes.get(id);
                return raw?.type === "subnet"
                  ? (raw.properties.routing_summary?.classification.ipv4 ??
                      undefined)
                  : undefined;
              },
              showAttachments,
              t,
            )
          }
          baseName={`infraviz-${index.snap.metadata.account_id}`}
        />
      </Panel>
    </ReactFlow>
  );
}

function ExportMenu({
  scene,
  baseName,
}: {
  scene: () => ReturnType<typeof buildScene> | null;
  baseName: string;
}) {
  const t = useT();
  const flow = useReactFlow();
  const run = async (kind: "svg" | "png" | "png-view" | "drawio") => {
    const s = scene();
    if (!s) return;
    if (kind === "svg")
      download(`${baseName}.svg`, toSvg(s, undefined, t), "image/svg+xml");
    if (kind === "drawio")
      download(`${baseName}.drawio`, toDrawio(s, t), "application/xml");
    if (kind === "png") {
      const pad = 16;
      download(
        `${baseName}.png`,
        await svgToPng(
          toSvg(s, undefined, t),
          s.width + 2 * pad,
          s.height + 2 * pad,
        ),
      );
    }
    if (kind === "png-view") {
      const { x, y, zoom } = flow.getViewport();
      const el = document.querySelector(".canvas") as HTMLElement;
      const w = el.clientWidth / zoom;
      const h = el.clientHeight / zoom;
      const svg = toSvg(s, [-x / zoom, -y / zoom, w, h], t);
      download(
        `${baseName}-view.png`,
        await svgToPng(svg, w, h, Math.max(2, zoom * 2)),
      );
    }
  };
  return (
    <details className="export-menu" data-testid="export-menu">
      <summary>{t("Export")}</summary>
      <div className="export-items">
        <button onClick={() => void run("svg")}>
          {t("SVG, whole diagram")}
        </button>
        <button onClick={() => void run("png")}>
          {t("PNG, whole diagram")}
        </button>
        <button onClick={() => void run("png-view")}>
          {t("PNG, current view")}
        </button>
        <button onClick={() => void run("drawio")}>{t("draw.io file")}</button>
      </div>
      <p className="muted">
        {t(
          "Exports follow what is drawn now: hidden types, folded target groups and the attachments toggle.",
        )}
      </p>
    </details>
  );
}

function Legend() {
  const t = useT();
  return (
    <details className="legend" open data-testid="legend">
      <summary>{t("Legend")}</summary>
      <ul>
        <li>
          <span className="swatch is-public" />
          {t("Subnet with a default route to an internet gateway")}
        </li>
        <li>
          <span className="swatch is-nat" />
          {t("Subnet whose default route goes to a NAT gateway")}
        </li>
        <li>
          <span className="swatch is-private" />
          {t("Subnet with no default route")}
        </li>
        <li>
          <span className="swatch is-blackhole" />
          {t("Subnet whose default route is a blackhole (target unavailable)")}
        </li>
        <li>
          <span className="swatch is-other" />
          {t("Subnet whose default route goes elsewhere, or is not classified")}
        </li>
        {(Object.keys(FAMILY_LABEL) as Family[]).map((f) => (
          <li key={f}>
            <span className={`swatch is-fam-${f}`} />
            {t(FAMILY_LABEL[f])}
          </li>
        ))}
        <li>
          <span className="sample-line" />
          {t("Stated by an AWS API field")}
        </li>
        <li>
          <span className="sample-line is-derived" />
          {t("Derived from other facts")}
        </li>
        <li>
          <span className="unresolved-badge is-inline">?</span>
          {t("Something could not be resolved")}
        </li>
      </ul>
    </details>
  );
}

export function Canvas() {
  return (
    <div className="canvas" data-testid="canvas">
      <ReactFlowProvider>
        <CanvasInner />
      </ReactFlowProvider>
    </div>
  );
}
