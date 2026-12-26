// UI language (owner decision 2026-12-25, SPEC §13-12): English and Korean.
// English source strings are the keys; a missing Korean entry falls back to English.
// Text written by the CLI into the snapshot (finding titles, reasons) stays as written.
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { KO } from "./ko";

export type Lang = "en" | "ko";
export type Vars = Record<string, string | number>;
export type Translate = (source: string, vars?: Vars) => string;

const STORAGE_KEY = "infraviz.lang";

export function translate(lang: Lang, source: string, vars?: Vars): string {
  const text = lang === "ko" ? (KO[source] ?? source) : source;
  if (!vars) return text;
  return text.replace(/\{(\w+)\}/g, (whole, name: string) =>
    name in vars ? String(vars[name]) : whole,
  );
}

function initialLang(): Lang {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved === "en" || saved === "ko") return saved;
  } catch {
    // storage blocked: fall through to the browser language
  }
  return navigator.language?.toLowerCase().startsWith("ko") ? "ko" : "en";
}

const LangContext = createContext<{
  lang: Lang;
  setLang: (lang: Lang) => void;
}>({ lang: "en", setLang: () => undefined });

export function LangProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(initialLang);
  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);
  const setLang = useCallback((next: Lang) => {
    setLangState(next);
    try {
      localStorage.setItem(STORAGE_KEY, next);
    } catch {
      // the choice still applies for this page
    }
  }, []);
  const value = useMemo(() => ({ lang, setLang }), [lang, setLang]);
  return <LangContext.Provider value={value}>{children}</LangContext.Provider>;
}

export function useLang() {
  return useContext(LangContext);
}

export function useT(): Translate {
  const { lang } = useContext(LangContext);
  return useCallback(
    (source: string, vars?: Vars) => translate(lang, source, vars),
    [lang],
  );
}

export function LangToggle() {
  const { lang, setLang } = useLang();
  return (
    <button
      className="quiet"
      data-testid="lang-toggle"
      lang={lang === "ko" ? "en" : "ko"}
      onClick={() => setLang(lang === "ko" ? "en" : "ko")}
    >
      {lang === "ko" ? "English" : "한국어"}
    </button>
  );
}
