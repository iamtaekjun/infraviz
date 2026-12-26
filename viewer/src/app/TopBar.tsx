import { LangToggle, useT } from "../i18n";
import { useViewer } from "./state";

export function TopBar({ onClose }: { onClose: () => void }) {
  const t = useT();
  const { state, dispatch } = useViewer();
  const meta = state.index.snap.metadata;
  const redaction = meta.redaction?.level ?? "none";
  const failed = (state.index.snap.collection?.summary ?? []).some(
    (s) => s.status === "failed" || s.status === "partial",
  );
  return (
    <header className="topbar">
      <div className="identity">
        <span className="wordmark">infraviz</span>
        <span className="account mono" title={t("AWS account")}>
          {meta.account_id}
        </span>
        <span className="generated">
          {t("Collected {time}", {
            time: new Date(meta.generated_at).toLocaleString(),
          })}
        </span>
        {redaction !== "none" && (
          <span className="badge" data-testid="badge-redaction">
            {t("Redacted: {level}", { level: redaction })}
          </span>
        )}
        {meta.scope?.trimmed && (
          <span className="badge" data-testid="badge-trimmed">
            {t("Trimmed")}
          </span>
        )}
      </div>
      <nav className="tabs" role="tablist" aria-label={t("Views")}>
        <button
          role="tab"
          aria-selected={state.tab === "diagram"}
          onClick={() => dispatch({ type: "tab", tab: "diagram" })}
        >
          {t("Diagram")}
        </button>
        <button
          role="tab"
          aria-selected={state.tab === "findings"}
          onClick={() => dispatch({ type: "tab", tab: "findings" })}
        >
          {t("Findings")}
          {(state.index.snap.findings ?? []).length > 0 && (
            <span className="tab-count">
              {(state.index.snap.findings ?? []).length}
            </span>
          )}
        </button>
        <button
          role="tab"
          aria-selected={state.tab === "coverage"}
          onClick={() => dispatch({ type: "tab", tab: "coverage" })}
        >
          {t("Coverage")}
          {failed && (
            <span className="dot" aria-label={t("has collection problems")} />
          )}
        </button>
        <button
          role="tab"
          aria-selected={state.tab === "diff"}
          onClick={() => dispatch({ type: "tab", tab: "diff" })}
        >
          {t("Diff")}
        </button>
      </nav>
      <div className="tools">
        {(state.tab === "diagram" || state.tab === "diff") && (
          <label className="toggle">
            <input
              type="checkbox"
              checked={state.showAttachments}
              onChange={(e) =>
                dispatch({ type: "attachments", on: e.target.checked })
              }
              data-testid="toggle-attachments"
            />
            {t("Attachments")}
          </label>
        )}
        <LangToggle />
        <button className="quiet" onClick={onClose}>
          {t("Open another file")}
        </button>
      </div>
    </header>
  );
}
