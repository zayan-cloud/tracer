"use client";
// Human decisions on AI output. Stored in this browser (localStorage) for the demo;
// a production version would write the same records to the company's own storage.
import { useCallback, useEffect, useState } from "react";

export type Decision = "approved" | "rejected" | "edited" | "confirmed";

export type LogEntry = {
  target: string; // finding ("F-003"), clause ("clause:7.1.5") or draft ("draft:CAR-26-011")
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

// ---- Backup: export to / import from a JSON file (no accounts, no server) ----
const FORMAT = "tracer-approvals";

export function exportApprovals(): string {
  const s = read();
  return JSON.stringify({ format: FORMAT, version: 1, exported_at: new Date().toISOString(), ...s }, null, 2);
}

function validEntry(e: unknown): e is LogEntry {
  if (!e || typeof e !== "object") return false;
  const x = e as Record<string, unknown>;
  return typeof x.target === "string" && /^(F-\d+|clause:[\d.]+|draft:[A-Z0-9-]+)$/.test(x.target)
    && ["approved", "rejected", "edited", "confirmed"].includes(String(x.decision))
    && typeof x.by === "string" && typeof x.at === "string" && !Number.isNaN(Date.parse(x.at));
}

export type ImportResult = { ok: true; added: number; updated: number; total: number } | { ok: false; error: string };

/** Merge a backup into this browser: for each finding/clause the most recent decision wins; logs are combined. */
export function importApprovals(text: string): ImportResult {
  let data: Record<string, unknown>;
  try { data = JSON.parse(text); } catch { return { ok: false, error: "That file isn't valid JSON. Pick a file exported from Tracer." }; }
  if (data?.format !== FORMAT || typeof data.decisions !== "object" || !Array.isArray(data.log))
    return { ok: false, error: "That file isn't a Tracer approvals export. Pick a file exported from the Approvals log." };
  const incoming = Object.values(data.decisions as Record<string, unknown>).filter(validEntry);
  const incomingLog = (data.log as unknown[]).filter(validEntry);
  const s = read();
  const decisions = { ...s.decisions };
  let added = 0, updated = 0;
  for (const e of incoming) {
    const cur = decisions[e.target];
    if (!cur) { decisions[e.target] = e; added++; }
    else if (Date.parse(e.at) > Date.parse(cur.at)) { decisions[e.target] = e; updated++; }
  }
  const seen = new Set(s.log.map((l) => `${l.target}|${l.at}|${l.decision}`));
  const log = [...s.log, ...incomingLog.filter((l) => !seen.has(`${l.target}|${l.at}|${l.decision}`))]
    .sort((a, b) => Date.parse(b.at) - Date.parse(a.at));
  const reviewer = s.reviewer || (typeof data.reviewer === "string" ? data.reviewer : "");
  write({ decisions, log, reviewer });
  return { ok: true, added, updated, total: Object.keys(decisions).length };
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
