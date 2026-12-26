// Findings and paths lists (SPEC §8.7 entry points b and c).
import { useMemo, useState } from "react";
import { useViewer } from "../app/state";
import { shortId } from "../graph/model";
import { VERDICT_LABEL, family, ports } from "../graph/paths";
import type { Finding } from "../types/snapshot";
import { labelOf } from "../load/lenient";
import { useT } from "../i18n";
import { typeLabel } from "../render/policy";

const SEVERITY_ORDER = ["high", "medium", "low", "info"];
const CATEGORY_LABEL: Record<string, string> = {
  configuration_exposure: "Exposed by configuration",
  potential_exposure: "Possibly exposed",
  configuration_risk: "Risky setting",
};

export function Findings() {
  const t = useT();
  const { state } = useViewer();
  const [mode, setMode] = useState<"findings" | "paths">("findings");
  const analysed = (state.index.snap.analysis_coverage ?? []).length > 0;
  if (!analysed)
    return (
      <main className="findings-view">
        <p className="empty">
          {t(
            "This snapshot has not been analysed. Run infraviz analyze FILE and open the result to see findings and paths.",
          )}
        </p>
      </main>
    );
  return (
    <main className="findings-view" data-testid="findings-view">
      <div className="segmented" role="tablist">
        <button
          role="tab"
          aria-selected={mode === "findings"}
          onClick={() => setMode("findings")}
        >
          {t("Findings ({count})", {
            count: (state.index.snap.findings ?? []).length,
          })}
        </button>
        <button
          role="tab"
          aria-selected={mode === "paths"}
          onClick={() => setMode("paths")}
        >
          {t("Paths ({count})", {
            count: (state.index.snap.paths ?? []).length,
          })}
        </button>
      </div>
      {mode === "findings" ? <FindingList /> : <PathList />}
      <p className="note">
        {t(
          "Results come from configuration only. Operating system firewalls, listening processes and application authentication are not checked.",
        )}
      </p>
    </main>
  );
}

function FindingList() {
  const t = useT();
  const { state, dispatch } = useViewer();
  const [severity, setSeverity] = useState("all");
  const list = useMemo(
    () =>
      [...(state.index.snap.findings ?? [])]
        .filter((f) => severity === "all" || f.severity === severity)
        .sort(
          (a, b) =>
            SEVERITY_ORDER.indexOf(a.severity) -
              SEVERITY_ORDER.indexOf(b.severity) ||
            a.title.localeCompare(b.title),
        ),
    [state.index.snap.findings, severity],
  );
  const open = (f: Finding) => {
    dispatch({ type: "tab", tab: "diagram" });
    dispatch({
      type: "select",
      selection: f.path_id
        ? { kind: "path", id: f.path_id }
        : { kind: "node", id: f.resource_ids[0] },
    });
  };
  return (
    <>
      <label className="filter">
        {t("Severity")}{" "}
        <select value={severity} onChange={(e) => setSeverity(e.target.value)}>
          <option value="all">{t("All")}</option>
          {SEVERITY_ORDER.map((s) => (
            <option key={s} value={s}>
              {t(s)}
            </option>
          ))}
        </select>
      </label>
      {list.length === 0 && <p className="empty">{t("No findings match.")}</p>}
      <ul className="finding-list">
        {list.map((f) => (
          <li
            key={f.id}
            className="finding"
            data-testid="finding"
            data-rule={f.rule_id}
          >
            <div className="finding-line">
              <span className={`severity is-${f.severity}`}>
                {t(f.severity)}
              </span>
              <span className="finding-title">{f.title}</span>
            </div>
            <p className="muted">
              {t(labelOf(CATEGORY_LABEL, f.category))},{" "}
              {t("{level} confidence", { level: t(f.confidence) })}.{" "}
              {t("Rule {id}.", { id: f.rule_id })} {f.description}
            </p>
            {(f.missing_data ?? []).length > 0 && (
              <p className="muted">
                {t("Missing:")} {(f.missing_data ?? []).join("; ")}
              </p>
            )}
            <button
              className="action-button"
              onClick={() => open(f)}
              data-testid="open-finding"
            >
              {f.path_id ? t("Show path") : t("Show resource")}
            </button>
          </li>
        ))}
      </ul>
    </>
  );
}

function PathList() {
  const t = useT();
  const { state, dispatch } = useViewer();
  const [verdict, setVerdict] = useState("all");
  const [fam, setFam] = useState("all");
  const [port, setPort] = useState("");
  const [type, setType] = useState("all");
  const name = (id: string) => state.index.nodes.get(id)?.name ?? shortId(id);
  const list = (state.index.snap.paths ?? []).filter((p) => {
    const dest = state.index.nodes.get(p.destination.node ?? "");
    const segs = p.segments ?? [];
    const n = Number(port);
    return (
      (verdict === "all" || p.verdict === verdict) &&
      (fam === "all" || p.source.family === fam) &&
      (type === "all" || dest?.type === type) &&
      (!port || segs.some((s) => s.port_range[0] <= n && n <= s.port_range[1]))
    );
  });
  const types = [
    ...new Set(
      (state.index.snap.paths ?? []).map(
        (p) => state.index.nodes.get(p.destination.node ?? "")?.type,
      ),
    ),
  ].filter(Boolean) as string[];
  return (
    <>
      <div className="filters">
        <select
          aria-label={t("Verdict")}
          value={verdict}
          onChange={(e) => setVerdict(e.target.value)}
        >
          <option value="all">{t("Any result")}</option>
          {Object.entries(VERDICT_LABEL).map(([k, v]) => (
            <option key={k} value={k}>
              {t(v)}
            </option>
          ))}
        </select>
        <select
          aria-label={t("Address family")}
          value={fam}
          onChange={(e) => setFam(e.target.value)}
        >
          <option value="all">{t("IPv4 and IPv6")}</option>
          <option value="ipv4">IPv4</option>
          <option value="ipv6">IPv6</option>
        </select>
        <select
          aria-label={t("Destination type")}
          value={type}
          onChange={(e) => setType(e.target.value)}
        >
          <option value="all">{t("Any destination")}</option>
          {types.map((dt) => (
            <option key={dt} value={dt}>
              {typeLabel(dt, t)}
            </option>
          ))}
        </select>
        <input
          aria-label={t("Port")}
          placeholder={t("Port")}
          inputMode="numeric"
          value={port}
          onChange={(e) => setPort(e.target.value.replace(/\D/g, ""))}
        />
      </div>
      <table className="data">
        <thead>
          <tr>
            <th>{t("Destination")}</th>
            <th>{t("Protocol")}</th>
            <th>{t("Zone")}</th>
            <th>{t("Result")}</th>
          </tr>
        </thead>
        <tbody>
          {list.map((p) => (
            <tr
              key={p.id}
              data-testid="path-row"
              className="clickable"
              onClick={() => {
                dispatch({ type: "tab", tab: "diagram" });
                dispatch({
                  type: "select",
                  selection: { kind: "path", id: p.id },
                });
              }}
            >
              <td>{name(p.destination.node ?? "")}</td>
              <td className="mono">
                {p.protocol.toUpperCase()} {ports(p)} {family(p)}
              </td>
              <td>{p.via?.az ?? ""}</td>
              <td>
                <span className={`verdict is-${p.verdict}`}>
                  {t(labelOf(VERDICT_LABEL, p.verdict))}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
