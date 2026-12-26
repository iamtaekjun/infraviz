// Resource Detail (SPEC §8.5): Overview, Network, Relationships, Findings, Data quality, Raw.
import { useState, type ReactNode } from "react";
import { useViewer, type Selection } from "../app/state";
import {
  type AnyNode,
  type SnapshotIndex,
  operationsFor,
  shortId,
} from "../graph/model";
import { discriminator } from "../graph/visible";
import { TypeGlyph } from "../render/icons";
import { typeLabel } from "../render/policy";
import { type Translate, useT } from "../i18n";
import type { Evidence, Relationship } from "../types/snapshot";
import { ERROR_CLASS_LABEL, STATUS_LABEL } from "../coverage/labels";
import { VERDICT_LABEL, family, ports } from "../graph/paths";
import { PathDetail } from "./PathDetail";
import { labelOf } from "../load/lenient";

const TABS = [
  "Overview",
  "Network",
  "Relationships",
  "Findings",
  "Data quality",
  "Raw",
] as const;
type DetailTab = (typeof TABS)[number];

export function Detail() {
  const t = useT();
  const { state } = useViewer();
  const { selection, index } = state;
  return (
    <aside className="detail" aria-label={t("Details")} data-testid="detail">
      {selection === null && (
        <div className="empty">
          <p>
            {t(
              "Select a resource in the diagram or the Explorer to see its details.",
            )}
          </p>
        </div>
      )}
      {selection?.kind === "node" && index.nodes.has(selection.id) && (
        <NodeDetail node={index.nodes.get(selection.id)!} key={selection.id} />
      )}
      {selection?.kind === "edge" && <EdgeDetail relIds={selection.relIds} />}
      {selection?.kind === "path" && (
        <PathDetail id={selection.id} key={selection.id} />
      )}
    </aside>
  );
}

function NodeDetail({ node }: { node: AnyNode }) {
  const t = useT();
  const [tab, setTab] = useState<DetailTab>("Overview");
  const { state } = useViewer();
  const unresolved = state.index.unresolvedBySubject.get(node.id)?.length ?? 0;
  return (
    <>
      <header className="detail-head">
        <TypeGlyph type={node.type} size={32} />
        <div>
          <h2 data-testid="detail-name">{node.name}</h2>
          <p className="detail-type">{typeLabel(node.type, t)}</p>
        </div>
      </header>
      <div className="detail-tabs" role="tablist">
        {TABS.map((name) => (
          <button
            key={name}
            role="tab"
            aria-selected={tab === name}
            onClick={() => setTab(name)}
          >
            {t(name)}
            {name === "Data quality" && unresolved > 0 ? (
              <span className="tab-count">{unresolved}</span>
            ) : null}
          </button>
        ))}
      </div>
      <div className="detail-body" role="tabpanel">
        {node.type === "target_group" && <TargetGroupToggle id={node.id} />}
        {tab === "Overview" && <Overview node={node} />}
        {tab === "Network" && <Network node={node} />}
        {tab === "Relationships" && <Relationships node={node} />}
        {tab === "Findings" && <Findings node={node} />}
        {tab === "Data quality" && <DataQuality node={node} />}
        {tab === "Raw" && (
          <pre className="raw">{JSON.stringify(node, null, 2)}</pre>
        )}
      </div>
    </>
  );
}

function TargetGroupToggle({ id }: { id: string }) {
  const t = useT();
  const { state, dispatch } = useViewer();
  const expanded = state.expandedTargetGroups.has(id);
  return (
    <button
      className="action-button"
      onClick={() => dispatch({ type: "toggleTargetGroup", id })}
    >
      {expanded ? t("Fold target group into the line") : t("Show target group")}
    </button>
  );
}

// ------------------------------------------------------------------ shared pieces

function NodeLink({ id }: { id: string }) {
  const { state, dispatch } = useViewer();
  const n = state.index.nodes.get(id);
  return (
    <button
      className="link"
      onClick={() =>
        dispatch({ type: "select", selection: { kind: "node", id } })
      }
      title={id}
    >
      {n ? n.name : shortId(id)}
    </button>
  );
}

function Certainty({ value }: { value: "confirmed" | "derived" }) {
  const t = useT();
  return (
    <span
      className={`certainty is-${value}`}
      title={
        value === "confirmed"
          ? t("Stated directly by an AWS API field")
          : t("Concluded from other confirmed facts; see the rule and premises")
      }
    >
      {t(value)}
    </span>
  );
}

export function EvidenceList({ evidence }: { evidence: Evidence[] }) {
  const t = useT();
  const { dispatch, state } = useViewer();
  if (evidence.length === 0)
    return (
      <p className="muted">
        {t("No evidence recorded (synthetic container).")}
      </p>
    );
  return (
    <ul className="evidence">
      {evidence.map((ev, i) => (
        <li key={i}>
          {ev.type === "api_field" ? (
            <>
              <span className="mono">{ev.operation}</span>
              <span className="mono muted">{ev.field_path}</span>
            </>
          ) : (
            <>
              <span>
                {t("Rule")} <span className="mono">{ev.rule_id}</span>
                {t(", based on:")}
              </span>
              <ul className="premises">
                {(ev.premises ?? []).map((p, j) => (
                  <li key={j}>
                    <button
                      className="link"
                      data-testid="premise-link"
                      onClick={() =>
                        dispatch({
                          type: "select",
                          selection:
                            p.ref_type === "relationship"
                              ? { kind: "edge", relIds: [p.id] }
                              : { kind: "node", id: p.id },
                        })
                      }
                    >
                      {p.ref_type === "relationship"
                        ? describeRel(
                            state.index,
                            state.index.rels.get(p.id),
                            t,
                          )
                        : `${state.index.nodes.get(p.id)?.name ?? shortId(p.id)} ${p.field ?? ""}`}
                    </button>
                  </li>
                ))}
              </ul>
            </>
          )}
        </li>
      ))}
    </ul>
  );
}

function describeRel(
  index: SnapshotIndex,
  rel: Relationship | undefined,
  t: Translate,
): string {
  if (!rel) return t("missing relationship");
  const name = (id: string) => index.nodes.get(id)?.name ?? shortId(id);
  return `${name(rel.source)} ${rel.kind.replaceAll("_", " ")} ${name(rel.target)}`;
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="field">
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  );
}

// ------------------------------------------------------------------ tabs

function Overview({ node }: { node: AnyNode }) {
  const t = useT();
  const tags = Object.entries(node.tags ?? {});
  return (
    <dl className="fields">
      <Field label={t("ID")}>
        <span className="mono selectable">{node.id}</span>
      </Field>
      <Field label={t("Region")}>{node.region ?? t("Global")}</Field>
      <Field label={t("Inside")}>
        {node.containment.parent ? (
          <NodeLink id={node.containment.parent} />
        ) : (
          t("Top level")
        )}{" "}
        <Certainty value={node.containment.certainty} />
      </Field>
      <Field label={t("Placement evidence")}>
        <EvidenceList evidence={node.containment.evidence ?? []} />
      </Field>
      <Field label={t("Tags")}>
        {tags.length === 0 ? (
          <span className="muted">{t("No tags")}</span>
        ) : (
          <ul className="tags">
            {tags.map(([k, v]) => (
              <li key={k}>
                <span className="mono">{k}</span> = {v}
              </li>
            ))}
          </ul>
        )}
      </Field>
      <Field label={t("Console")}>
        {node.console_url ? (
          <a href={node.console_url} target="_blank" rel="noreferrer">
            {t("Open in AWS console")}
          </a>
        ) : (
          <span className="muted">
            {t("No verified console link for this type")}
          </span>
        )}
      </Field>
    </dl>
  );
}

function relsOf(
  index: SnapshotIndex,
  id: string,
  kind: string,
  dir: "out" | "in" = "out",
) {
  return (
    (dir === "out" ? index.relsBySource : index.relsByTarget).get(id) ?? []
  ).filter((r) => r.kind === kind);
}

function subnetOf(index: SnapshotIndex, node: AnyNode): AnyNode | undefined {
  if (node.type === "subnet") return node;
  let cur = node.containment.parent;
  while (cur) {
    const n = index.nodes.get(cur);
    if (!n) return undefined;
    if (n.type === "subnet") return n;
    cur = n.containment.parent;
  }
  return undefined;
}

function Network({ node }: { node: AnyNode }) {
  const t = useT();
  const { index } = useViewer().state;
  const enis =
    node.type === "eni"
      ? [node]
      : relsOf(index, node.id, "eni_attached_to", "in").map((r) =>
          index.nodes.get(r.source)!,
        );
  const sgHolders =
    node.type === "ec2_instance" ? enis.map((e) => e.id) : [node.id];
  const sgIds = [
    ...new Set(
      sgHolders.flatMap((h) =>
        relsOf(index, h, "uses_security_group").map((r) => r.target),
      ),
    ),
  ];
  const subnet = subnetOf(index, node);
  const acl = subnet
    ? relsOf(index, subnet.id, "subnet_network_acl")[0]
    : undefined;
  const rt = subnet
    ? relsOf(index, subnet.id, "subnet_route_table")[0]
    : undefined;
  const sections: ReactNode[] = [];

  if (enis.length) {
    sections.push(
      <section key="eni">
        <h3>{t("Network interfaces")}</h3>
        <table className="data">
          <thead>
            <tr>
              <th>{t("Interface")}</th>
              <th>{t("Subnet")}</th>
              <th>{t("Private IPv4")}</th>
              <th>{t("Public IPv4")}</th>
              <th>IPv6</th>
            </tr>
          </thead>
          <tbody>
            {enis.map(
              (e) =>
                e.type === "eni" && (
                  <tr key={e.id}>
                    <td>
                      <NodeLink id={e.id} />
                    </td>
                    <td className="mono">{e.properties.subnet_id}</td>
                    <td className="mono">
                      {e.properties.private_ipv4s?.join(", ")}
                    </td>
                    <td className="mono">
                      {e.properties.public_ipv4 ?? t("None")}
                    </td>
                    <td className="mono">
                      {e.properties.ipv6_addresses?.join(", ") || t("None")}
                    </td>
                  </tr>
                ),
            )}
          </tbody>
        </table>
      </section>,
    );
  }
  if (subnet && subnet.type === "subnet") {
    const rs = subnet.properties.routing_summary;
    sections.push(
      <section key="routing">
        <h3>
          {t("Routing for")} <NodeLink id={subnet.id} />
        </h3>
        {rs ? (
          <dl className="fields compact">
            <Field label={t("IPv4 default route")}>
              {rs.ipv4_default
                ? `${rs.ipv4_default.target_type} ${rs.ipv4_default.target_id ?? ""} (${rs.ipv4_default.state})`
                : t("None")}{" "}
              <span className="tag">
                {rs.classification.ipv4.replaceAll("_", " ")}
              </span>
            </Field>
            <Field label={t("IPv6 default route")}>
              {rs.ipv6_default
                ? `${rs.ipv6_default.target_type} ${rs.ipv6_default.target_id ?? ""} (${rs.ipv6_default.state})`
                : t("None")}{" "}
              <span className="tag">
                {rs.classification.ipv6.replaceAll("_", " ")}
              </span>
            </Field>
            {rs.has_more_specific_routes_to_appliances && (
              <Field label={t("Note")}>
                {t(
                  "Some routes send traffic to an appliance; path results for this subnet have low confidence.",
                )}
              </Field>
            )}
          </dl>
        ) : (
          <p className="muted">
            {t("Route table association was not collected.")}
          </p>
        )}
        <p className="muted">
          {t(
            "A public route only means a default route to an internet gateway. Whether anything is reachable depends on addresses, NACLs and security groups.",
          )}
        </p>
        {rt && <RouteTable id={rt.target} />}
      </section>,
    );
  }
  if (sgIds.length) {
    sections.push(
      <section key="sg">
        <h3>{t("Security group rules")}</h3>
        <SgRules ids={sgIds} />
      </section>,
    );
  }
  if (acl) {
    const n = index.nodes.get(acl.target);
    if (n?.type === "network_acl")
      sections.push(
        <section key="acl">
          <h3>
            {t("Network ACL")} <NodeLink id={n.id} />
          </h3>
          <table className="data">
            <thead>
              <tr>
                <th>{t("Rule")}</th>
                <th>{t("Direction")}</th>
                <th>{t("Protocol")}</th>
                <th>{t("Ports")}</th>
                <th>CIDR</th>
                <th>{t("Action")}</th>
              </tr>
            </thead>
            <tbody>
              {(n.properties.entries ?? []).map((e, i) => (
                <tr key={i}>
                  <td>{e.rule_number}</td>
                  <td>{e.egress ? t("Outbound") : t("Inbound")}</td>
                  <td>{protocolName(e.protocol, t)}</td>
                  <td>
                    {e.port_range
                      ? `${e.port_range[0]}–${e.port_range[1]}`
                      : t("All")}
                  </td>
                  <td className="mono">{e.cidr_v4 ?? e.cidr_v6}</td>
                  <td className={`action is-${e.action}`}>{t(e.action)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>,
      );
  }
  if (node.type === "security_group")
    sections.push(<SgRules key="self" ids={[node.id]} />);
  if (node.type === "route_table")
    sections.push(<RouteTable key="self" id={node.id} />);
  return sections.length ? (
    <>{sections}</>
  ) : (
    <p className="muted">{t("No network details for this resource type.")}</p>
  );
}

function protocolName(p: string, t: Translate): string {
  return (
    { "-1": t("All"), "6": "TCP", "17": "UDP", "1": "ICMP", "58": "ICMPv6" }[
      p
    ] ?? p.toUpperCase()
  );
}

function SgRules({ ids }: { ids: string[] }) {
  const t = useT();
  const { index } = useViewer().state;
  const rows = ids.flatMap((id) => {
    const sg = index.nodes.get(id);
    if (sg?.type !== "security_group") return [];
    return [
      ...(sg.properties.ingress ?? []).map((r) => ({
        sg,
        dir: t("Inbound"),
        r,
      })),
      ...(sg.properties.egress ?? []).map((r) => ({
        sg,
        dir: t("Outbound"),
        r,
      })),
    ];
  });
  return (
    <table className="data">
      <thead>
        <tr>
          <th>{t("Group")}</th>
          <th>{t("Direction")}</th>
          <th>{t("Protocol")}</th>
          <th>{t("Ports")}</th>
          <th>{t("Source")}</th>
        </tr>
      </thead>
      <tbody>
        {rows.map(({ sg, dir, r }, i) => (
          <tr key={i}>
            <td>
              <NodeLink id={sg.id} />
            </td>
            <td>{dir}</td>
            <td>{protocolName(r.protocol, t)}</td>
            <td>
              {r.from_port === null || r.from_port === undefined
                ? t("All")
                : r.from_port === r.to_port
                  ? r.from_port
                  : `${r.from_port}–${r.to_port}`}
            </td>
            <td>
              {(r.sources ?? []).map((s, j) => (
                <span key={j} className={`source is-${s.kind}`}>
                  <span className="mono">{s.value}</span>{" "}
                  <span className="muted">{t(sourceKind(s.kind))}</span>
                </span>
              ))}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function sourceKind(kind: string): string {
  return (
    {
      cidr_v4: "IPv4 range",
      cidr_v6: "IPv6 range",
      sg: "security group",
      prefix_list: "prefix list",
    }[kind] ?? kind
  );
}

function RouteTable({ id }: { id: string }) {
  const t = useT();
  const { index } = useViewer().state;
  const rt = index.nodes.get(id);
  if (rt?.type !== "route_table") return null;
  return (
    <table className="data">
      <caption>
        {t("Routes in")} <NodeLink id={id} />
      </caption>
      <thead>
        <tr>
          <th>{t("Destination")}</th>
          <th>{t("Target")}</th>
          <th>{t("State")}</th>
        </tr>
      </thead>
      <tbody>
        {(rt.properties.routes ?? []).map((r, i) => (
          <tr
            key={i}
            className={r.state === "blackhole" ? "is-blackhole" : undefined}
          >
            <td className="mono">{r.destination}</td>
            <td className="mono">
              {r.target_type}
              {r.target_id ? ` ${r.target_id}` : ""}
            </td>
            <td>{r.state}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function RelationshipItem({ rel, self }: { rel: Relationship; self?: string }) {
  const t = useT();
  const other = rel.source === self ? rel.target : rel.source;
  const outgoing = rel.source === self;
  const disc = discriminator(rel);
  return (
    <li className="rel" data-testid="relationship">
      <div className="rel-line">
        <span className="rel-kind">{rel.kind.replaceAll("_", " ")}</span>
        {self ? (
          <>
            <span className="muted">{outgoing ? t("to") : t("from")}</span>{" "}
            <NodeLink id={other} />
          </>
        ) : (
          <>
            <NodeLink id={rel.source} />{" "}
            <span className="muted">{t("to")}</span>{" "}
            <NodeLink id={rel.target} />
          </>
        )}
        <Certainty value={rel.certainty} />
      </div>
      {disc && <p className="mono muted">{disc}</p>}
      <details>
        <summary>{t("Evidence")}</summary>
        <EvidenceList evidence={rel.evidence} />
      </details>
    </li>
  );
}

function Relationships({ node }: { node: AnyNode }) {
  const t = useT();
  const { index } = useViewer().state;
  const all = [
    ...(index.relsBySource.get(node.id) ?? []),
    ...(index.relsByTarget.get(node.id) ?? []),
  ];
  const groups: [string, Relationship[]][] = [
    ["Attachments", all.filter((r) => r.category === "network_attachment")],
    ["Traffic", all.filter((r) => r.category === "traffic")],
  ];
  if (all.length === 0)
    return (
      <p className="muted">
        {t("No relationships recorded for this resource.")}
      </p>
    );
  return (
    <>
      {groups.map(([title, rels]) =>
        rels.length ? (
          <section key={title}>
            <h3>{t(title)}</h3>
            <ul className="rels">
              {rels.map((r) => (
                <RelationshipItem key={r.id} rel={r} self={node.id} />
              ))}
            </ul>
          </section>
        ) : null,
      )}
    </>
  );
}

function Findings({ node }: { node: AnyNode }) {
  const t = useT();
  const { state, dispatch } = useViewer();
  const { index } = state;
  const findings = index.findingsByResource.get(node.id) ?? [];
  const analysed = (index.snap.analysis_coverage ?? []).length > 0;
  const inbound = (index.snap.paths ?? []).filter(
    (p) => p.destination.node === node.id,
  );
  if (!analysed)
    return (
      <p className="muted">
        {t(
          "This snapshot has not been analysed. Run infraviz analyze to add exposure findings.",
        )}
      </p>
    );
  const show = (id: string) =>
    dispatch({ type: "select", selection: { kind: "path", id } });
  return (
    <>
      <section>
        <h3>{t("Findings")}</h3>
        {findings.length === 0 ? (
          <p className="muted">{t("No findings for this resource.")}</p>
        ) : (
          <ul className="rels">
            {findings.map((f) => (
              <li key={f.id} className="rel">
                <div className="rel-line">
                  <span className={`severity is-${f.severity}`}>
                    {t(f.severity)}
                  </span>{" "}
                  {f.title}
                </div>
                <p className="muted">
                  {f.category.replaceAll("_", " ")},{" "}
                  {t("{level} confidence", { level: t(f.confidence) })}
                </p>
                {f.path_id && (
                  <button className="link" onClick={() => show(f.path_id!)}>
                    {t("Show path")}
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>
      <section>
        <h3>{t("Paths from the internet")}</h3>
        {inbound.length === 0 ? (
          <p className="muted">
            {t("No internet path ends at this resource.")}
          </p>
        ) : (
          <ul className="rels" data-testid="inbound-paths">
            {inbound.map((p) => (
              <li key={p.id} className="rel">
                <button className="link" onClick={() => show(p.id)}>
                  {p.protocol.toUpperCase()} {ports(p)} {family(p)}
                  {p.via?.az ? `, ${p.via.az}` : ""}
                </button>{" "}
                <span className={`verdict is-${p.verdict}`}>
                  {t(labelOf(VERDICT_LABEL, p.verdict))}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  );
}

function DataQuality({ node }: { node: AnyNode }) {
  const t = useT();
  const { index } = useViewer().state;
  const unresolved = index.unresolvedBySubject.get(node.id) ?? [];
  const ops = operationsFor(index, node.type).filter(
    (o) => o.status !== "success",
  );
  return (
    <>
      <section>
        <h3>{t("Unresolved")}</h3>
        {unresolved.length === 0 ? (
          <p className="muted">{t("Nothing unresolved for this resource.")}</p>
        ) : (
          <ul className="rels">
            {unresolved.map((u) => (
              <li key={u.id} className="rel" data-testid="unresolved-item">
                <div className="rel-line">
                  <span className="rel-kind">
                    {u.expected_kind.replaceAll("_", " ")}
                  </span>
                  <span className="tag">{u.reason.replaceAll("_", " ")}</span>
                </div>
                {u.detail && <p>{u.detail}</p>}
                {(u.candidates ?? []).length > 0 && (
                  <p>
                    {t("Candidates:")}{" "}
                    {(u.candidates ?? []).map((c) => (
                      <NodeLink key={c} id={c} />
                    ))}
                  </p>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>
      <section>
        <h3>
          {t("Collection for this resource type ({type})", {
            type: typeLabel(node.type, t),
          })}
        </h3>
        {ops.length === 0 ? (
          <p className="muted">{t("Every related API call succeeded.")}</p>
        ) : (
          <ul className="rels">
            {ops.map((o, i) => (
              <li key={i} className="rel">
                <span className="mono">
                  {o.service}:{o.operation}
                </span>{" "}
                {o.region ?? t("global")}: {t(labelOf(STATUS_LABEL, o.status))}
                {o.error_class
                  ? `, ${t(labelOf(ERROR_CLASS_LABEL, o.error_class))}`
                  : ""}
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  );
}

// ------------------------------------------------------------------ edge selection

function EdgeDetail({ relIds }: { relIds: string[] }) {
  const t = useT();
  const { state, dispatch } = useViewer();
  const rels = relIds
    .map((id) => state.index.rels.get(id))
    .filter((r): r is Relationship => !!r);
  const tg =
    rels.find((r) => r.kind === "listener_forwards")?.target ??
    rels.find((r) => r.kind === "targets")?.source;
  const expanded = tg ? state.expandedTargetGroups.has(tg) : false;
  return (
    <>
      <header className="detail-head">
        <div>
          <h2 data-testid="detail-name">
            {rels.length > 1 ? t("Collapsed connection") : t("Relationship")}
          </h2>
          {rels.length > 1 && (
            <p className="detail-type">
              {t("This line stands for {count} recorded relationships.", {
                count: rels.length,
              })}
            </p>
          )}
        </div>
      </header>
      <div className="detail-body">
        {tg && (
          <button
            className="action-button"
            onClick={() => dispatch({ type: "toggleTargetGroup", id: tg })}
          >
            {expanded
              ? t("Fold target group into the line")
              : t("Show target group")}
          </button>
        )}
        <ul className="rels">
          {rels.map((r) => (
            <RelationshipItem key={r.id} rel={r} />
          ))}
        </ul>
      </div>
    </>
  );
}

export type { Selection };
