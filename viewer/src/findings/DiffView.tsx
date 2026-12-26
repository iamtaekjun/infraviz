// Snapshot diff list (SPEC §8.8). The canvas next to it colours the same changes.
import { useState } from "react";
import { useViewer } from "../app/state";
import { CLASS_LABEL, changeTarget, visibleChanges } from "../graph/diff";
import { loadDiff } from "../load/validateDiff";
import type { Change } from "../types/diff";
import { labelOf } from "../load/lenient";
import { useT } from "../i18n";

export function DiffPanel() {
  const t = useT();
  const { state, dispatch } = useViewer();
  const [error, setError] = useState<string | null>(null);
  const diff = state.diff;

  const onFile = async (file: File) => {
    try {
      const result = loadDiff(JSON.parse(await file.text()), state.index.snap);
      if (result.ok) {
        setError(null);
        dispatch({ type: "diff", diff: result.diff, warning: result.warning });
      } else setError(t(result.error));
    } catch {
      setError(t("{name} is not JSON.", { name: file.name }));
    }
  };

  if (!diff)
    return (
      <aside className="explorer diff-panel" aria-label={t("Changes")}>
        <div className="empty">
          <p>
            {t(
              "Compare two snapshots with infraviz diff OLD NEW --out changes.json, open the newer snapshot here, then open the diff file.",
            )}
          </p>
          <label className="primary-button">
            {t("Choose diff file")}
            <input
              type="file"
              accept="application/json,.json"
              data-testid="diff-input"
              onChange={(e) => e.target.files?.[0] && onFile(e.target.files[0])}
            />
          </label>
          {error && (
            <p className="load-error" role="alert">
              {error}
            </p>
          )}
        </div>
      </aside>
    );

  const changes = visibleChanges(diff, state.showVolatile);
  const groups = new Map<string, Change[]>();
  for (const c of changes)
    groups.set(c.classification, [...(groups.get(c.classification) ?? []), c]);
  const replaced = new Map(
    (diff.replacement_candidates ?? []).flatMap((r) => [
      [r.removed, r],
      [r.added, r],
    ]),
  );

  return (
    <aside
      className="explorer diff-panel"
      aria-label={t("Changes")}
      data-testid="diff-panel"
    >
      <div className="pane-head">
        <p className="diff-head">
          {t("{count} changes since {time}", {
            count: changes.length,
            time: new Date(diff.old.generated_at).toLocaleString(),
          })}
        </p>
        <label className="toggle">
          <input
            type="checkbox"
            checked={state.showVolatile}
            data-testid="toggle-volatile"
            onChange={(e) =>
              dispatch({ type: "volatile", on: e.target.checked })
            }
          />
          {t("Include volatile changes ({count})", {
            count: (diff.volatile_changes ?? []).length,
          })}
        </label>
        {state.diffWarning && <p className="note">{t(state.diffWarning)}</p>}
      </div>
      <div className="diff-list">
        {changes.length === 0 && (
          <p className="empty">{t("No structural changes.")}</p>
        )}
        {Object.keys(CLASS_LABEL)
          .filter((k) => groups.has(k))
          .map((k) => (
            <details
              key={k}
              open={k !== "property_changed"}
              className="diff-group"
              data-testid={`diff-group-${k}`}
            >
              <summary>
                {t(labelOf(CLASS_LABEL, k))}{" "}
                <span className="count">{groups.get(k)!.length}</span>
              </summary>
              <ul className="plain">
                {groups.get(k)!.map((c) => (
                  <li key={c.id} className={`diff-change is-${k}`}>
                    <button
                      className="link"
                      data-testid="diff-change"
                      onClick={() => {
                        const target = changeTarget(c);
                        if (target)
                          dispatch({ type: "select", selection: target });
                      }}
                    >
                      {c.summary}
                    </button>
                    {replaced.has(c.subject) && (
                      <span
                        className="tag"
                        title={t(
                          "Same type, Name tag and parent. A display hint only.",
                        )}
                      >
                        {t("possible replacement")}
                      </span>
                    )}
                    {(c.impact ?? []).length > 0 && k !== "exposure_change" && (
                      <p className="muted">
                        {t("Affects")}{" "}
                        {(c.impact ?? [])
                          .map(
                            (id) =>
                              state.index.nodes.get(id)?.name ??
                              id.split("/").pop(),
                          )
                          .join(", ")}
                      </p>
                    )}
                  </li>
                ))}
              </ul>
            </details>
          ))}
      </div>
    </aside>
  );
}
