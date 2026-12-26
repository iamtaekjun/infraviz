// Traffic path detail (SPEC §8.7): AZ comparison, port segments, rule context, hop table.
import { useViewer } from "../app/state";
import { shortId } from "../graph/model";
import {
  HOP_LABEL,
  VERDICT_LABEL,
  azSiblings,
  family,
  pathIndex,
  ports,
} from "../graph/paths";
import type { Path } from "../types/snapshot";
import { EvidenceList } from "./Detail";
import { labelOf } from "../load/lenient";
import { type Translate, useT } from "../i18n";

function Result({ value }: { value: string }) {
  const t = useT();
  return (
    <span className={`result is-${value}`} data-result={value}>
      {t(value.replace("_", " "))}
    </span>
  );
}

export function PathDetail({ id }: { id: string }) {
  const t = useT();
  const { state, dispatch } = useViewer();
  const paths = pathIndex(state.index.snap);
  const path = paths.get(id);
  if (!path)
    return <p className="empty">{t("This path is not in the snapshot.")}</p>;
  const siblings = azSiblings(state.index.snap, path);
  const name = (nodeId: string | null | undefined) =>
    nodeId ? (state.index.nodes.get(nodeId)?.name ?? shortId(nodeId)) : "";
  const select = (nodeId: string) =>
    dispatch({ type: "select", selection: { kind: "node", id: nodeId } });
  const attrs = path.attributes;
  const via = path.via ?? {};

  return (
    <div data-testid="path-detail">
      <header className="detail-head">
        <div>
          <h2 data-testid="detail-name">
            {t("Internet to {name}", { name: name(path.destination.node) })}
          </h2>
          <p className="detail-type">
            {path.protocol.toUpperCase()} {ports(path)}, {family(path)}.{" "}
            <span
              className={`verdict is-${path.verdict}`}
              data-testid="path-verdict"
            >
              {t(labelOf(VERDICT_LABEL, path.verdict))}
            </span>
          </p>
        </div>
      </header>
      <div className="detail-body">
        {siblings.length > 1 && (
          <div
            className="az-tabs"
            role="tablist"
            aria-label={t("Availability zones")}
          >
            {siblings.map((s) => (
              <button
                key={s.id}
                role="tab"
                aria-selected={s.id === path.id}
                className={`az-tab is-${s.verdict}`}
                data-testid="az-tab"
                onClick={() =>
                  dispatch({
                    type: "select",
                    selection: { kind: "path", id: s.id },
                  })
                }
              >
                {s.via?.az}
                <span className="az-verdict">
                  {t(labelOf(VERDICT_LABEL, s.verdict))}
                </span>
              </button>
            ))}
          </div>
        )}
        {siblings.length > 1 &&
          new Set(siblings.map((s) => s.verdict)).size > 1 && (
            <p className="note" data-testid="az-mismatch">
              {t(
                "Availability zones disagree. Clients resolve the load balancer to every zone, so one open zone is enough to reach it.",
              )}
            </p>
          )}

        {(path.segments ?? []).length > 1 && (
          <section>
            <h3>{t("Ports")}</h3>
            <table className="data" data-testid="segments">
              <thead>
                <tr>
                  <th>{t("Ports")}</th>
                  <th>{t("Result")}</th>
                </tr>
              </thead>
              <tbody>
                {(path.segments ?? []).map((s, i) => (
                  <tr key={i}>
                    <td className="mono">
                      {s.port_range[0] === s.port_range[1]
                        ? s.port_range[0]
                        : `${s.port_range[0]}–${s.port_range[1]}`}
                    </td>
                    <td>
                      <Result value={s.verdict} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        )}

        {path.planner === "lb_inbound" &&
          (via.target_group || attrs?.terminates_at_listener) && (
            <section>
              <h3>{t("Listener")}</h3>
              <dl className="fields compact">
                {via.rule_priority !== undefined &&
                  via.rule_priority !== null && (
                    <div className="field">
                      <dt>{t("Rule priority")}</dt>
                      <dd>{String(via.rule_priority)}</dd>
                    </div>
                  )}
                {via.conditions_summary && (
                  <div className="field">
                    <dt>{t("Conditions")}</dt>
                    <dd className="mono">{via.conditions_summary}</dd>
                  </div>
                )}
                {via.target_group && (
                  <div className="field">
                    <dt>{t("Target group")}</dt>
                    <dd>{name(via.target_group)}</dd>
                  </div>
                )}
                {attrs?.requires_authentication && (
                  <div className="field">
                    <dt>{t("Authentication")}</dt>
                    <dd>{t("Required before forwarding")}</dd>
                  </div>
                )}
                {attrs?.terminates_at_listener && (
                  <div className="field">
                    <dt>{t("Backend")}</dt>
                    <dd>
                      {t("None: the listener answers or redirects itself")}
                    </dd>
                  </div>
                )}
              </dl>
            </section>
          )}
        {(attrs?.restricted_sources ?? []).length > 0 && (
          <p className="note">
            {t(
              "Also allowed from specific ranges, which this analysis does not treat as the whole internet:",
            )}{" "}
            <span className="mono">
              {attrs!.restricted_sources!.join(", ")}
            </span>
          </p>
        )}
        {attrs?.failover_verdict && attrs.failover_verdict !== path.verdict && (
          <p className="note">
            {t("After a failover to the standby zone:")}{" "}
            {t(labelOf(VERDICT_LABEL, attrs.failover_verdict))}.
          </p>
        )}

        <section>
          <h3>{t("Hops")}</h3>
          <ol className="hops" data-testid="hop-table">
            {(path.hops ?? []).map((h) => {
              const results = [
                ...new Set((h.segments ?? []).map((s) => s.result)),
              ];
              return (
                <li
                  key={h.seq}
                  className="hop"
                  data-testid="hop-row"
                  data-hop={h.hop}
                >
                  <div className="hop-line">
                    <span className="hop-name">
                      {HOP_LABEL[h.hop] ? t(HOP_LABEL[h.hop]) : h.hop}
                    </span>
                    {h.node && (
                      <button className="link" onClick={() => select(h.node!)}>
                        {name(h.node)}
                      </button>
                    )}
                    <span className="hop-results">
                      {results.length === 1 ? (
                        <Result value={results[0]} />
                      ) : (
                        (h.segments ?? []).map((s, i) => (
                          <span key={i} className="mono">
                            {s.port_range[0]}–{s.port_range[1]}{" "}
                            <Result value={s.result} />{" "}
                          </span>
                        ))
                      )}
                    </span>
                  </div>
                  {(h.missing_data ?? []).map((m, i) => (
                    <p key={i} className="muted">
                      {m}
                    </p>
                  ))}
                  {(h.partial_ranges ?? []).length > 0 && (
                    <p className="muted">
                      {t("Earlier rules for specific ranges:")}{" "}
                      {(h.partial_ranges ?? [])
                        .map((r) => `${r.cidr} ${r.action} (#${r.rule_number})`)
                        .join(", ")}
                    </p>
                  )}
                  {(h.candidates ?? []).length > 0 && (
                    <details open data-testid="candidates">
                      <summary>{t("Candidate subnets")}</summary>
                      <ul className="plain">
                        {(h.candidates ?? []).map((c) => (
                          <li key={c.subnet_id}>
                            <button
                              className="link"
                              onClick={() => select(c.subnet_id)}
                            >
                              {name(c.subnet_id)}
                            </button>{" "}
                            <Result value={c.result} />
                          </li>
                        ))}
                      </ul>
                    </details>
                  )}
                  {(h.evidence ?? []).length > 0 && (
                    <details>
                      <summary>{t("Evidence")}</summary>
                      <EvidenceList evidence={h.evidence ?? []} />
                    </details>
                  )}
                </li>
              );
            })}
          </ol>
        </section>
      </div>
    </div>
  );
}

export function pathTitle(
  p: Path,
  name: (id: string) => string,
  t: Translate = (s) => s,
): string {
  return (
    t("{protocol} {ports} {family} to {name}", {
      protocol: p.protocol.toUpperCase(),
      ports: ports(p),
      family: family(p),
      name: name(p.destination.node ?? ""),
    }) + (p.via?.az ? `, ${p.via.az}` : "")
  );
}
