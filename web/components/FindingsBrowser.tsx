"use client";
import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import type { Clause, Finding, Verified } from "@/lib/data";
import { readApprovals, useApprovals, type Decision, type LogEntry } from "@/lib/approvals";
import { Card, EvidenceList, SeverityBadge } from "@/components/ui";
import { humanPct } from "@/components/HumanVerified";

const SEVS = ["major", "minor", "observation"] as const;
type Before = Record<string, unknown>;
type DecideFn = (f: Finding, d: Decision, before: Before, after: Before) => void;

function claimText(v: unknown): string {
  if (v && typeof v === "object" && "text" in (v as Record<string, unknown>)) return String((v as Record<string, unknown>).text);
  return typeof v === "string" ? v : JSON.stringify(v);
}

function DecisionBadge({ d }: { d?: LogEntry }) {
  if (!d) return <span className="text-[11px] px-2 py-0.5 rounded border border-neutral-200 text-neutral-500 shrink-0">proposed</span>;
  const style = d.decision === "approved" ? "bg-emerald-50 text-emerald-800 border-emerald-200"
    : d.decision === "rejected" ? "bg-neutral-100 text-neutral-600 border-neutral-300"
    : "bg-sky-50 text-sky-800 border-sky-200";
  return <span className={`text-[11px] px-2 py-0.5 rounded border shrink-0 ${style}`}>{d.decision === "approved" ? "✓ " : ""}{d.decision} by {d.by}</span>;
}

function FindingCard({ f, onDecide, onUndo }: { f: Finding; onDecide: DecideFn; onUndo: (id: string) => void }) {
  const { decisions } = useApprovals();
  const d = decisions[f.id];
  const edited = d?.decision === "edited" ? (d.after as { title?: string; severity?: string; note?: string }) : null;
  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState(f.title);
  const [severity, setSeverity] = useState<string>(f.severity);
  const [note, setNote] = useState("");
  const claims = f.claims.filter(Boolean);
  const before = { title: f.title, severity: f.severity };
  const hasLeft = claims.length > 0 || f.evidence_for.length > 0;

  return (
    <Card className={`p-4 scroll-mt-24 ${d?.decision === "rejected" ? "opacity-60" : ""} ${d?.decision === "approved" ? "border-emerald-300" : ""}`}>
      <div id={f.id} className="flex flex-wrap items-start gap-2">
        <span className="text-xs text-neutral-400 tabular-nums pt-0.5">{f.id}</span>
        <h3 className="font-medium flex-1 min-w-0 basis-60">{edited?.title ?? f.title}</h3>
        <SeverityBadge s={edited?.severity ?? f.severity} />
        <DecisionBadge d={d} />
      </div>
      <div className="text-xs text-neutral-500 mt-1 flex flex-wrap gap-x-3">
        {f.clauses.map((c) => <span key={c.id}>{c.id} {c.title}</span>)}
        <span>· {f.verdict === "contradicted" ? <b className="text-red-700">claim contradicted</b> : "gap found by a rule"}</span>
      </div>
      <p className="text-sm text-neutral-700 mt-2">{f.explanation}</p>

      <div className={`grid gap-4 mt-3 ${hasLeft ? "md:grid-cols-2" : ""}`}>
        {hasLeft && (
          <div className="bg-sky-50/50 rounded-md p-3 min-w-0">
            <div className="text-[11px] uppercase tracking-wide text-neutral-500 mb-2">
              {claims.length ? "What the documents claim" : "What the company itself says"}
            </div>
            {claims.length > 0 && (
              <ul className="space-y-2">
                {claims.map((c) => c && (
                  <li key={c.id} className="border-l-2 border-sky-300 pl-3">
                    <div className="text-xs text-neutral-500">
                      <span className="font-medium text-neutral-800 break-all">{c.source_file.split("/").pop()}</span> · {c.loc}
                    </div>
                    <div className="quote mt-0.5 break-words">“{c.quote}”</div>
                    {c.translation && <div className="text-xs text-neutral-500">EN (glossary, partial): {c.translation}</div>}
                    <div className="text-xs text-neutral-500 mt-0.5">{c.subject} · {c.predicate} = {claimText(c.value)}</div>
                  </li>
                ))}
              </ul>
            )}
            {f.evidence_for.length > 0 && (
              <div className={claims.length ? "mt-3" : ""}>
                {claims.length > 0 && <div className="text-[11px] text-neutral-500 mb-1">Also saying so</div>}
                <EvidenceList items={f.evidence_for} />
              </div>
            )}
          </div>
        )}
        <div className="bg-red-50/40 rounded-md p-3 min-w-0">
          <div className="text-[11px] uppercase tracking-wide text-neutral-500 mb-2">What the evidence shows</div>
          <EvidenceList items={f.evidence_against} />
        </div>
      </div>
      {f.recommended_action && <p className="text-xs text-neutral-600 mt-3"><b>Suggested action:</b> {f.recommended_action}</p>}
      {edited?.note && <p className="text-xs text-sky-800 mt-1"><b>Reviewer note:</b> {edited.note}</p>}

      <div className="flex flex-wrap gap-2 mt-3 items-center">
        <button onClick={() => onDecide(f, "approved", before, { ...before, decision: "approved" })}
                className="text-sm px-4 py-2 rounded-md bg-emerald-700 text-white hover:bg-emerald-800 font-medium">
          {d?.decision === "approved" ? "✓ Approved" : "Approve"}
        </button>
        <button onClick={() => setEditing((x) => !x)}
                className="text-sm px-3 py-2 rounded-md border border-neutral-300 hover:bg-neutral-50">Edit</button>
        <button onClick={() => onDecide(f, "rejected", before, { decision: "rejected" })}
                className="text-sm px-3 py-2 rounded-md border border-neutral-300 hover:bg-neutral-50">Reject</button>
        {d && <button onClick={() => onUndo(f.id)} className="text-xs text-neutral-500 hover:underline ml-1">Undo</button>}
        <span className="text-xs text-neutral-400 ml-auto">rule confidence {f.confidence}</span>
      </div>
      {editing && (
        <div className="mt-3 grid gap-2 bg-neutral-50 p-3 rounded-md">
          <label className="text-xs text-neutral-600">Title
            <input value={title} onChange={(e) => setTitle(e.target.value)} className="mt-1 w-full border border-neutral-300 rounded px-2 py-1 text-sm" />
          </label>
          <label className="text-xs text-neutral-600">Severity
            <select value={severity} onChange={(e) => setSeverity(e.target.value)} className="mt-1 block border border-neutral-300 rounded px-2 py-1 text-sm">
              {SEVS.map((s) => <option key={s}>{s}</option>)}
            </select>
          </label>
          <label className="text-xs text-neutral-600">Note
            <textarea value={note} onChange={(e) => setNote(e.target.value)} rows={2} className="mt-1 w-full border border-neutral-300 rounded px-2 py-1 text-sm" />
          </label>
          <div>
            <button onClick={() => { onDecide(f, "edited", before, { title, severity, note }); setEditing(false); }}
                    className="text-sm px-3 py-1.5 rounded-md bg-neutral-900 text-white">Save edit</button>
          </div>
        </div>
      )}
    </Card>
  );
}

type Toast = { title: string; lines: string[]; before: number; after: number; key: number };

export function ReviewerDialog({ onSave, onCancel }: { onSave: (name: string) => void; onCancel: () => void }) {
  const [name, setName] = useState("");
  const ref = useRef<HTMLInputElement>(null);
  useEffect(() => {
    ref.current?.focus();
    const esc = (e: KeyboardEvent) => e.key === "Escape" && onCancel();
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [onCancel]);
  return (
    <div className="fixed inset-0 z-50 bg-black/30 flex items-end sm:items-center justify-center p-4" role="dialog" aria-modal="true" aria-labelledby="reviewer-title">
      <form onSubmit={(e) => { e.preventDefault(); if (name.trim()) onSave(name.trim()); }}
            className="bg-white rounded-lg shadow-xl w-full max-w-sm p-5 space-y-3">
        <h2 id="reviewer-title" className="font-semibold">Who is reviewing?</h2>
        <p className="text-sm text-neutral-600">Every decision is logged with the reviewer’s name and time. The AI never approves its own findings.</p>
        <label className="block text-xs text-neutral-600">Your name
          <input ref={ref} value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Teresa Lindgren"
                 className="mt-1 w-full border border-neutral-300 rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-neutral-400" />
        </label>
        <div className="flex gap-2 justify-end">
          <button type="button" onClick={onCancel} className="text-sm px-3 py-2 rounded-md border border-neutral-300">Cancel</button>
          <button type="submit" disabled={!name.trim()} className="text-sm px-4 py-2 rounded-md bg-neutral-900 text-white disabled:opacity-40">Save and continue</button>
        </div>
      </form>
    </div>
  );
}

export default function FindingsBrowser({ findings, verified, clauses, aiPct }: {
  findings: Finding[]; verified: Verified[]; clauses: Clause[]; aiPct: number;
}) {
  const [sev, setSev] = useState<string>("all");
  const [clause, setClause] = useState<string>("all");
  const [q, setQ] = useState("");
  const [show, setShow] = useState<"open" | "all">("all");
  const { decisions, log, clearAll, decide, undo, setReviewer, ready } = useApprovals();
  const [pending, setPending] = useState<null | (() => void)>(null);
  const [toast, setToast] = useState<Toast | null>(null);
  const [flash, setFlash] = useState(false);
  const h = humanPct(clauses, decisions);
  const reviewed = Object.keys(decisions).filter((k) => k.startsWith("F-")).length;

  const clauseIds = useMemo(() => [...new Set(findings.flatMap((f) => f.clauses.map((c) => c.id)))].sort((a, b) =>
    a.localeCompare(b, undefined, { numeric: true })), [findings]);
  const list = findings.filter((f) =>
    (sev === "all" || f.severity === sev) &&
    (clause === "all" || f.clauses.some((c) => c.id === clause)) &&
    (show === "all" || !decisions[f.id]) &&
    (!q || JSON.stringify(f).toLowerCase().includes(q.toLowerCase())));

  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), 7000);
    return () => clearTimeout(t);
  }, [toast]);

  function withReviewer(action: () => void) {
    if (readApprovals().reviewer.trim()) action();
    else setPending(() => action);
  }

  function report(f: Finding, decision: Decision, beforePct: ReturnType<typeof humanPct>) {
    const now = readApprovals().decisions;
    const after = humanPct(clauses, now);
    const lines = f.clauses
      .map((c) => clauses.find((x) => x.id === c.id))
      .filter((c): c is Clause => !!c && c.id.split(".").length <= 2)
      .map((c) => {
        const done = c.findings.filter((id) => now[id]).length;
        if (after.verified.includes(c.id) && !beforePct.verified.includes(c.id))
          return `Clause ${c.id} is now verified as ${c.status}${c.status === "Missing" ? " (confirming a gap adds no points)" : ""}.`;
        return `Clause ${c.id}: ${done} of ${c.findings.length} findings reviewed.`;
      });
    setToast({ title: `${f.id} ${decision} by ${readApprovals().reviewer}`, lines, before: beforePct.pct, after: after.pct, key: Date.now() });
    if (after.pct !== beforePct.pct || after.confirmed !== beforePct.confirmed) {
      setFlash(true);
      setTimeout(() => setFlash(false), 1600);
    }
  }

  const onDecide: DecideFn = (f, decision, before, after) =>
    withReviewer(() => {
      const b = humanPct(clauses, readApprovals().decisions);
      decide(f.id, decision, before, after);
      report(f, decision, b);
    });

  return (
    <div className="space-y-3">
      <Card className={`p-3 flex flex-wrap items-center gap-x-6 gap-y-2 transition-colors duration-500 ${flash ? "bg-emerald-50 border-emerald-300" : ""}`}>
        <div>
          <div className="text-xs text-neutral-500">Human-verified readiness</div>
          <div className="text-xl font-semibold tabular-nums">{ready ? h.pct : 0}% <span className="text-sm font-normal text-neutral-500">of {aiPct}% AI-estimated</span></div>
        </div>
        <div className="text-sm text-neutral-600"><b className="tabular-nums">{ready ? h.confirmed : 0}</b> of {h.total} clauses verified</div>
        <div className="text-sm text-neutral-600"><b className="tabular-nums">{ready ? reviewed : 0}</b> of {findings.length} findings reviewed</div>
        <Link href="/readiness" className="text-sm text-neutral-600 hover:underline sm:ml-auto">Readiness map →</Link>
      </Card>

      <div className="grid lg:grid-cols-[1fr_18rem] gap-4 items-start">
        <div className="space-y-3 min-w-0">
          <Card className="p-3 flex flex-wrap gap-2 items-center text-sm">
            <select value={sev} onChange={(e) => setSev(e.target.value)} className="border border-neutral-300 rounded px-2 py-1" aria-label="Severity">
              <option value="all">All severities</option>
              {SEVS.map((s) => <option key={s} value={s}>{s}</option>)}
            </select>
            <select value={clause} onChange={(e) => setClause(e.target.value)} className="border border-neutral-300 rounded px-2 py-1" aria-label="Clause">
              <option value="all">All clauses</option>
              {clauseIds.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
            <select value={show} onChange={(e) => setShow(e.target.value as "open" | "all")} className="border border-neutral-300 rounded px-2 py-1" aria-label="Review status">
              <option value="all">All findings</option>
              <option value="open">Not yet reviewed</option>
            </select>
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search (e.g. AV-CAL-006)" aria-label="Search"
                   className="border border-neutral-300 rounded px-2 py-1 flex-1 min-w-[10rem]" />
            <span className="text-xs text-neutral-500">{list.length} shown</span>
          </Card>
          {list.map((f) => <FindingCard key={f.id} f={f} onDecide={onDecide} onUndo={undo} />)}

          <h2 className="font-medium pt-4">Claims that check out ({verified.length})</h2>
          <p className="text-sm text-neutral-600 -mt-2">Tracer marks true claims too: these were recounted or matched against primary records.</p>
          {verified.map((v) => (
            <Card key={v.id} className="p-4">
              <div className="flex flex-wrap gap-2 items-start">
                <span className="text-xs text-neutral-400 pt-0.5">{v.id}</span>
                <h3 className="font-medium flex-1 min-w-0 basis-60">{v.title}</h3>
                <span className="text-[11px] px-2 py-0.5 rounded border bg-emerald-50 text-emerald-800 border-emerald-200">supported</span>
              </div>
              <div className={`grid gap-4 mt-2 ${v.claims.filter(Boolean).length ? "md:grid-cols-2" : ""}`}>
                {v.claims.filter(Boolean).length > 0 && (
                  <div className="bg-sky-50/50 rounded-md p-3 min-w-0">
                    <div className="text-[11px] uppercase tracking-wide text-neutral-500 mb-2">Claim</div>
                    {v.claims.filter(Boolean).map((c) => c && (
                      <div key={c.id}><div className="text-xs text-neutral-500 break-all">{c.source_file.split("/").pop()} · {c.loc}</div><div className="quote break-words">“{c.quote}”</div></div>
                    ))}
                  </div>
                )}
                <div className="bg-emerald-50/40 rounded-md p-3 min-w-0">
                  <div className="text-[11px] uppercase tracking-wide text-neutral-500 mb-2">Evidence</div>
                  <EvidenceList items={v.evidence_for} />
                </div>
              </div>
            </Card>
          ))}
        </div>

        <Card className="p-3 lg:sticky lg:top-4">
          <div className="flex items-center justify-between">
            <h2 className="font-medium text-sm">Approvals log</h2>
            {log.length > 0 && <button onClick={clearAll} className="text-xs text-neutral-500 hover:underline">Clear</button>}
          </div>
          <p className="text-xs text-neutral-500 mt-1">Who decided what, when, and what changed. Stored in this browser.</p>
          <ul className="mt-2 space-y-2 max-h-[70vh] overflow-auto">
            {log.length === 0 && <li className="text-xs text-neutral-400">No decisions yet.</li>}
            {log.map((l, i) => (
              <li key={i} className="text-xs border-b border-neutral-100 pb-2">
                <div><b>{l.target}</b> {l.decision}{l.after?.decision === "undone" ? " (undone)" : ""}</div>
                <div className="text-neutral-500">{l.by} · {new Date(l.at).toLocaleString()}</div>
                {l.decision === "edited" && l.before && l.after && (
                  <div className="text-neutral-600 mt-0.5">
                    {String(l.before.severity)} → {String(l.after.severity)}
                    {l.before.title !== l.after.title && <div className="mt-0.5">“{String(l.after.title)}”</div>}
                  </div>
                )}
              </li>
            ))}
          </ul>
        </Card>
      </div>

      {pending && (
        <ReviewerDialog
          onCancel={() => setPending(null)}
          onSave={(name) => { setReviewer(name); const act = pending; setPending(null); setTimeout(act, 0); }}
        />
      )}
      {toast && (
        <div key={toast.key} role="status" aria-live="polite"
             className="fixed bottom-4 left-4 right-4 sm:left-auto sm:w-96 z-40 bg-neutral-900 text-white rounded-lg shadow-xl p-4">
          <div className="flex items-start gap-3">
            <span className="text-emerald-400 text-lg leading-none">✓</span>
            <div className="flex-1 min-w-0">
              <div className="font-medium text-sm">{toast.title}</div>
              <ul className="text-xs text-neutral-300 mt-1 space-y-0.5">{toast.lines.map((l) => <li key={l}>{l}</li>)}</ul>
              <div className="text-sm mt-2">
                Human-verified readiness: <b className="tabular-nums">{toast.before}%</b> → <b className="tabular-nums text-emerald-400">{toast.after}%</b>
              </div>
            </div>
            <button onClick={() => setToast(null)} className="text-neutral-400 hover:text-white text-sm" aria-label="Dismiss">✕</button>
          </div>
        </div>
      )}
    </div>
  );
}
