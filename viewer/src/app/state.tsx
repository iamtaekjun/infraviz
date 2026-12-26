// Viewer state: one snapshot, one selection shared by Explorer, Canvas and Detail (SPEC §8.4).
import {
  createContext,
  useContext,
  useMemo,
  useReducer,
  type ReactNode,
} from "react";
import { buildIndex, shortId, type SnapshotIndex } from "../graph/model";
import type { SnapshotDiff } from "../types/diff";
import type { Snapshot } from "../types/snapshot";

export type Selection =
  | { kind: "node"; id: string }
  | { kind: "edge"; relIds: string[] }
  | { kind: "path"; id: string }
  | null;
export type Tab = "diagram" | "findings" | "coverage" | "diff";

export interface ViewerState {
  index: SnapshotIndex;
  selection: Selection;
  scope: string | null;
  showAttachments: boolean;
  expandedTargetGroups: ReadonlySet<string>;
  tab: Tab;
  diff: SnapshotDiff | null;
  diffWarning: string | null;
  showVolatile: boolean;
}

type Action =
  | { type: "select"; selection: Selection }
  | { type: "scope"; scope: string | null }
  | { type: "attachments"; on: boolean }
  | { type: "toggleTargetGroup"; id: string }
  | { type: "tab"; tab: Tab }
  | { type: "diff"; diff: SnapshotDiff | null; warning: string | null }
  | { type: "volatile"; on: boolean };

function reducer(state: ViewerState, action: Action): ViewerState {
  switch (action.type) {
    case "select":
      return { ...state, selection: action.selection };
    case "scope":
      return { ...state, scope: action.scope };
    case "attachments":
      return { ...state, showAttachments: action.on };
    case "toggleTargetGroup": {
      const next = new Set(state.expandedTargetGroups);
      if (next.has(action.id)) next.delete(action.id);
      else next.add(action.id);
      return { ...state, expandedTargetGroups: next };
    }
    case "tab":
      return { ...state, tab: action.tab };
    case "diff":
      return {
        ...state,
        diff: action.diff,
        diffWarning: action.warning,
        selection: null,
      };
    case "volatile":
      return { ...state, showVolatile: action.on };
  }
}

const Ctx = createContext<{
  state: ViewerState;
  dispatch: (a: Action) => void;
} | null>(null);

export function ViewerProvider({
  snapshot,
  children,
}: {
  snapshot: Snapshot;
  children: ReactNode;
}) {
  const index = useMemo(() => buildIndex(snapshot), [snapshot]);
  const defaultScope = snapshot.metadata.scope?.default_view?.vpc_ids?.length
    ? ([...index.nodes.values()].find(
        (n) =>
          n.type === "vpc" &&
          snapshot.metadata.scope?.default_view?.vpc_ids?.includes(
            shortId(n.id),
          ),
      )?.id ?? null)
    : null;
  const [state, dispatch] = useReducer(reducer, {
    index,
    selection: null,
    scope: defaultScope,
    showAttachments: false,
    expandedTargetGroups: new Set<string>(),
    tab: "diagram",
    diff: null,
    diffWarning: null,
    showVolatile: false,
  });
  return <Ctx.Provider value={{ state, dispatch }}>{children}</Ctx.Provider>;
}

export function useViewer() {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useViewer outside ViewerProvider");
  return ctx;
}

export function selectedNodeId(selection: Selection): string | null {
  return selection?.kind === "node" ? selection.id : null;
}
