import type { ElkNode } from "elkjs/lib/elk-api";
import type { View } from "../graph/visible";
import { type Layout, fromElk, toElk } from "./elk";

let worker: Worker | null = null;
let seq = 0;
const pending = new Map<
  number,
  { resolve: (n: ElkNode) => void; reject: (e: Error) => void }
>();

function getWorker(): Worker {
  if (!worker) {
    worker = new Worker(new URL("./elk.worker.ts", import.meta.url), {
      type: "module",
    });
    worker.onmessage = (
      event: MessageEvent<{ id: number; result?: ElkNode; error?: string }>,
    ) => {
      const p = pending.get(event.data.id);
      if (!p) return;
      pending.delete(event.data.id);
      if (event.data.result) p.resolve(event.data.result);
      else p.reject(new Error(event.data.error ?? "layout failed"));
    };
  }
  return worker;
}

export async function layoutView(
  view: View,
): Promise<{ layout: Layout; ms: number }> {
  const started = performance.now();
  const id = ++seq;
  const result = await new Promise<ElkNode>((resolve, reject) => {
    pending.set(id, { resolve, reject });
    getWorker().postMessage({ id, graph: toElk(view) });
  });
  return {
    layout: fromElk(result),
    ms: Math.round(performance.now() - started),
  };
}
