import { useState } from "react";
import { LangToggle, useT } from "../i18n";

export function Landing({
  onFile,
  onSample,
  message,
}: {
  onFile: (file: File) => void;
  onSample: () => void;
  message: string | null;
}) {
  const t = useT();
  const [over, setOver] = useState(false);
  return (
    <main
      className={`landing${over ? " is-over" : ""}`}
      onDragOver={(e) => {
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        setOver(false);
        const file = e.dataTransfer.files[0];
        if (file) onFile(file);
      }}
    >
      <div className="landing-lang">
        <LangToggle />
      </div>
      <div className="landing-plate">
        <h1>{t("Open a snapshot to draw your AWS network")}</h1>
        <p>
          {t(
            "Drop the JSON file that infraviz scan wrote, or choose it. The file stays in this browser; nothing is uploaded.",
          )}
        </p>
        <div className="landing-actions">
          <label className="primary-button">
            {t("Choose snapshot file")}
            <input
              type="file"
              accept="application/json,.json"
              data-testid="file-input"
              onChange={(e) => e.target.files?.[0] && onFile(e.target.files[0])}
            />
          </label>
          <button className="quiet" onClick={onSample}>
            {t("View the sample account")}
          </button>
        </div>
        {message && (
          <p className="load-error" role="alert">
            {message}
          </p>
        )}
      </div>
    </main>
  );
}
