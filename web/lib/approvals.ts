"use client";
// Human decisions on AI output. Stored in this browser (localStorage) for the demo;
// a production version would write the same records to the company's own storage.
import { useCallback, useEffect, useState } from "react";

export type Decision = "approved" | "rejected" | "edited" | "confirmed";

export type LogEntry = {
  target: string; // finding id ("F-003") or clause ("clause:7.1.5")
  decision: Decision;
  by: string;
  at: string; // ISO timestamp
  before: Record<string, unknown> | null;
  after: Record<string, unknown> | null;
  note?: string;
};

type Store = { decisions: Record<string, LogEntry>; log: LogEntry[]; reviewer: string };

const KEY = "tracer.approvals.v1";
const EVENT = "tracer-approvals-changed";
const empty: Store = { decisions: {}, log: [], reviewer: "" };

export function readApprovals(): Store {
  return read();
}

function read(): Store {
  if (typeof window === "undefined") return empty;
  try {
    return { ...empty, ...JSON.parse(window.localStorage.getItem(KEY) || "{}") };
  } catch {
    return empty;
  }
}

function write(s: Store) {
  window.localStorage.setItem(KEY, JSON.stringify(s));
  window.dispatchEvent(new Event(EVENT));
}

export function useApprovals() {
  const [store, setStore] = useState<Store>(empty);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    const sync = () => setStore(read());
    sync();
    setReady(true);
    window.addEventListener(EVENT, sync);
    window.addEventListener("storage", sync);
    return () => {
      window.removeEventListener(EVENT, sync);
      window.removeEventListener("storage", sync);
    };
  }, []);

  const decide = useCallback(
    (target: string, decision: Decision, before: LogEntry["before"], after: LogEntry["after"], note?: string) => {
      const s = read();
      const entry: LogEntry = { target, decision, by: s.reviewer || "Unnamed reviewer", at: new Date().toISOString(), before, after, note };
      write({ ...s, decisions: { ...s.decisions, [target]: entry }, log: [entry, ...s.log] });
    },
    [],
  );

  const undo = useCallback((target: string) => {
    const s = read();
    const prev = s.decisions[target];
    if (!prev) return;
    const { [target]: _removed, ...rest } = s.decisions;
    void _removed;
    const entry: LogEntry = { target, decision: prev.decision, by: s.reviewer || "Unnamed reviewer", at: new Date().toISOString(), before: { decision: prev.decision }, after: { decision: "undone" } };
    write({ ...s, decisions: rest, log: [entry, ...s.log] });
  }, []);

  const setReviewer = useCallback((name: string) => {
    write({ ...read(), reviewer: name });
  }, []);

  const clearAll = useCallback(() => write({ ...empty, reviewer: read().reviewer }), []);

  return { ...store, ready, decide, undo, setReviewer, clearAll };
}
