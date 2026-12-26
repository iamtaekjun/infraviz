import { useEffect, useState } from "react";
import sample from "../../examples/sample-snapshot.json";
import { Landing } from "./app/Landing";
import { ViewerProvider, useViewer } from "./app/state";
import { TopBar } from "./app/TopBar";
import { Canvas } from "./canvas/Canvas";
import { Coverage } from "./coverage/Coverage";
import { Detail } from "./detail/Detail";
import { Explorer } from "./explorer/Explorer";
import { DiffPanel } from "./findings/DiffView";
import { Findings } from "./findings/Findings";
import { type LoadResult, loadSnapshot } from "./load/validate";
import type { Snapshot } from "./types/snapshot";
import { type Translate, useT } from "./i18n";

function explain(
  result: Exclude<LoadResult, { ok: true }>,
  t: Translate,
): string {
  switch (result.kind) {
    case "major_mismatch":
      return t(
        'This file uses schema {version}, which this viewer cannot read. Run "infraviz migrate FILE --to 2.0" and open the result.',
        { version: result.version || t("(missing)") },
      );
    case "schema":
      return t("This file is not a valid infraviz snapshot: {errors}", {
        errors: result.errors.slice(0, 3).join("; "),
      });
    case "integrity":
      return t(
        'This snapshot refers to resources it does not contain: {errors}. Run "infraviz validate FILE" for the full list.',
        { errors: result.errors.slice(0, 3).join("; ") },
      );
  }
}

function Shell({ onClose }: { onClose: () => void }) {
  const { state } = useViewer();
  return (
    <div className="shell">
      <TopBar onClose={onClose} />
      {state.tab === "diff" ? (
        <div className="panes">
          <DiffPanel />
          <Canvas />
          <Detail />
        </div>
      ) : state.tab === "findings" ? (
        <Findings />
      ) : state.tab === "diagram" ? (
        <div className="panes">
          <Explorer />
          <Canvas />
          <Detail />
        </div>
      ) : (
        <Coverage />
      )}
    </div>
  );
}

export default function App() {
  const t = useT();
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const accept = (doc: unknown) => {
    const result = loadSnapshot(doc);
    if (result.ok) {
      setSnapshot(result.snapshot);
      setMessage(null);
    } else setMessage(explain(result, t));
  };

  // `infraviz serve` exposes the snapshot at /snapshot.json (SPEC §8.1). Absent otherwise.
  useEffect(() => {
    fetch("./snapshot.json")
      .then((r) => (r.ok ? r.json() : null))
      .then((doc) => doc && accept(doc))
      .catch(() => undefined);
  }, []);

  if (!snapshot) {
    return (
      <Landing
        message={message}
        onSample={() => accept(sample)}
        onFile={async (file) => {
          try {
            // Load timing for SPEC §10.5: read + parse + schema + integrity (1-3).
            const started = performance.now();
            accept(JSON.parse(await file.text()));
            document.body.dataset.loadMs = String(
              Math.round(performance.now() - started),
            );
          } catch {
            setMessage(
              t(
                '{name} is not JSON. Choose the file written by "infraviz scan".',
                {
                  name: file.name,
                },
              ),
            );
          }
        }}
      />
    );
  }
  return (
    <ViewerProvider
      snapshot={snapshot}
      key={snapshot.metadata.generated_at + snapshot.metadata.account_id}
    >
      <Shell onClose={() => setSnapshot(null)} />
    </ViewerProvider>
  );
}
