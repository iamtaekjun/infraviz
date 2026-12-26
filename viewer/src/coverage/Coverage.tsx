// Collection Coverage (SPEC §8.6): service × region matrix, per-operation causes, analysis coverage.
import { useState } from "react";
import { useViewer } from "../app/state";
import type { CollectionOperation, CollectionStatus } from "../types/snapshot";
import { ERROR_CLASS_HELP, ERROR_CLASS_LABEL, STATUS_LABEL } from "./labels";
import { labelOf } from "../load/lenient";
import { type Translate, useT } from "../i18n";

const GLOBAL = "global";
const SERVICE_NAMES: Record<string, string> = {
  sts: "STS",
  ec2: "EC2 / VPC",
  elbv2: "Load balancing",
  rds: "RDS",
  ecs: "ECS",
  lambda: "Lambda",
  s3: "S3",
  s3control: "S3 account settings",
};
// Always unsupported (SPEC §5.6). Shown so a missing resource is not mistaken for an empty account.
const UNSUPPORTED = [
  "Classic Load Balancer",
  "API Gateway, CloudFront, Lambda function URLs",
  "EKS pods and services",
  "Transit Gateway, VPC peering and VPN beyond the route",
  "S3 directory buckets",
];

export function Coverage() {
  const t = useT();
  const { state } = useViewer();
  const ops = state.index.snap.collection?.operations ?? [];
  const summary = state.index.snap.collection?.summary ?? [];
  const services = [...new Set(summary.map((s) => s.service))].filter(
    (s) => s !== "sts",
  );
  const regions = [...new Set(summary.map((s) => s.region ?? GLOBAL))].sort(
    (a, b) => (a === GLOBAL ? 1 : b === GLOBAL ? -1 : a.localeCompare(b)),
  );
  const cell = (svc: string, region: string) =>
    summary.find((s) => s.service === svc && (s.region ?? GLOBAL) === region);
  const [open, setOpen] = useState<{ svc: string; region: string } | null>(
    () => {
      const bad = summary.find(
        (s) => s.status === "failed" || s.status === "partial",
      );
      return bad ? { svc: bad.service, region: bad.region ?? GLOBAL } : null;
    },
  );
  const openOps = open
    ? ops.filter(
        (o) => o.service === open.svc && (o.region ?? GLOBAL) === open.region,
      )
    : [];

  return (
    <main className="coverage" data-testid="coverage">
      <p className="coverage-summary" data-testid="coverage-summary">
        {sentence(services, summary, t)}
      </p>
      <div className="matrix-wrap">
        <table
          className="matrix"
          aria-label={t("Collection status by service and region")}
        >
          <thead>
            <tr>
              <th scope="col">{t("Service")}</th>
              {regions.map((r) => (
                <th key={r} scope="col">
                  {r === GLOBAL ? t("Global") : r}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {services.map((svc) => (
              <tr key={svc}>
                <th scope="row">{t(SERVICE_NAMES[svc] ?? svc)}</th>
                {regions.map((r) => {
                  const c = cell(svc, r);
                  if (!c) return <td key={r} className="cell is-none" />;
                  const active = open?.svc === svc && open.region === r;
                  return (
                    <td
                      key={r}
                      className={`cell is-${c.status}${active ? " is-open" : ""}`}
                    >
                      <button
                        onClick={() => setOpen({ svc, region: r })}
                        aria-expanded={active}
                        data-testid={`cell-${svc}-${r}`}
                        data-status={c.status}
                      >
                        {t(labelOf(STATUS_LABEL, c.status))}
                      </button>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {open && (
        <section className="ops" aria-label={t("Operations")}>
          <h2>
            {t(SERVICE_NAMES[open.svc] ?? open.svc)},{" "}
            {open.region === GLOBAL ? t("global") : open.region}
          </h2>
          <table className="data">
            <thead>
              <tr>
                <th>{t("Operation")}</th>
                <th>{t("Result")}</th>
                <th>{t("Cause")}</th>
                <th>{t("IAM action")}</th>
              </tr>
            </thead>
            <tbody>
              {openOps.map((o) => (
                <OperationRow key={o.operation} op={o} />
              ))}
            </tbody>
          </table>
        </section>
      )}
      <section className="analysis">
        <h2>{t("Analysis coverage")}</h2>
        {(state.index.snap.analysis_coverage ?? []).length === 0 ? (
          <p className="muted">
            {t(
              "This snapshot has not been analysed, so no rule results are available. Run infraviz analyze to add them.",
            )}
          </p>
        ) : (
          <table className="data">
            <thead>
              <tr>
                <th>{t("Rule")}</th>
                <th>{t("Region")}</th>
                <th>{t("Status")}</th>
                <th>{t("Reason")}</th>
              </tr>
            </thead>
            <tbody>
              {(state.index.snap.analysis_coverage ?? []).map((a, i) => (
                <tr key={i}>
                  <td className="mono">{a.rule_id}</td>
                  <td>{a.region ?? t("Global")}</td>
                  <td>{t(a.status.replaceAll("_", " "))}</td>
                  <td>{a.detail ?? a.reason_code?.replaceAll("_", " ")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <h3>{t("Never collected")}</h3>
        <ul className="plain">
          {UNSUPPORTED.map((u) => (
            <li key={u}>{t(u)}</li>
          ))}
        </ul>
      </section>
    </main>
  );
}

function OperationRow({ op }: { op: CollectionOperation }) {
  const t = useT();
  const [copied, setCopied] = useState(false);
  const needsAction = op.error_class === "permission" && op.required_iam_action;
  return (
    <tr className={`op is-${op.status}`} data-testid={`op-${op.operation}`}>
      <td className="mono">{op.operation}</td>
      <td>
        {t(labelOf(STATUS_LABEL, op.status))}
        {op.items
          ? `, ${t(op.items === 1 ? "{n} item" : "{n} items", { n: op.items })}`
          : ""}
      </td>
      <td>
        {op.error_class ? (
          <>
            <strong data-testid="error-class">
              {t(labelOf(ERROR_CLASS_LABEL, op.error_class))}
            </strong>
            {op.error_code && (
              <span className="mono muted"> {op.error_code}</span>
            )}
            <p className="muted">{t(ERROR_CLASS_HELP[op.error_class])}</p>
          </>
        ) : (
          (op.detail ?? "")
        )}
        {op.error_class && op.detail && <p className="muted">{op.detail}</p>}
      </td>
      <td>
        {op.required_iam_action && (
          <span className="mono">{op.required_iam_action}</span>
        )}
        {needsAction && (
          <button
            className="copy"
            onClick={() => {
              void navigator.clipboard
                ?.writeText(op.required_iam_action!)
                .then(() => setCopied(true));
            }}
          >
            {copied ? t("Copied") : t("Copy")}
          </button>
        )}
      </td>
    </tr>
  );
}

function sentence(
  services: string[],
  summary: {
    service: string;
    region?: string | null;
    status: CollectionStatus;
  }[],
  t: Translate,
): string {
  const statusOf = (svc: string): CollectionStatus => {
    const order: CollectionStatus[] = [
      "failed",
      "partial",
      "success",
      "not_applicable",
      "skipped",
    ];
    const own = summary.filter((s) => s.service === svc).map((s) => s.status);
    return order.find((o) => own.includes(o)) ?? "skipped";
  };
  const ok = services.filter((s) =>
    ["success", "not_applicable"].includes(statusOf(s)),
  );
  const problems = services
    .filter((s) => ["failed", "partial"].includes(statusOf(s)))
    .map((s) =>
      statusOf(s) === "failed"
        ? t("{service} failed", { service: t(SERVICE_NAMES[s] ?? s) })
        : t("{service} was only partly collected", {
            service: t(SERVICE_NAMES[s] ?? s),
          }),
    );
  const head = t("{ok} of {total} services collected completely.", {
    ok: ok.length,
    total: services.length,
  });
  return problems.length ? `${head} ${problems.join("; ")}.` : head;
}
