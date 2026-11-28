"use client";
import { useMemo, useState } from "react";
import type { Finding, Verified } from "@/lib/data";
import { useApprovals, type LogEntry } from "@/lib/approvals";
import { Card, EvidenceList, SeverityBadge } from "@/components/ui";

const SEVS = ["major", "minor", "observation"] as const;

function claimText(v: unknown): string {
  if (v && typeof v === "object" && "text" in (v as Record<string, unknown>)) return String((v as Record<string, unknown>).text);
  return typeof v === "string" ? v : JSON.stringify(v);
}

function DecisionBadge({ d }: { d?: LogEntry }) {
  if (!d) return <span className="text-[11px] px-2 py-0.5 rounded border border-neutral-200 text-neutral-500">proposed</span>;
  const style = d.decision === "approved" ? "bg-emerald-50 text-emerald-800 border-emerald-200"
    : d.decision === "rejected" ? "bg-neutral-100 text-neutral-600 border-neutral-300 line-through"
    : "bg-sky-50 text-sky-800 border-sky-200";
  return <span className={`text-[11px] px-2 py-0.5 rounded border ${style}`}>{d.decision} by {d.by}</span>;
}

function FindingCard({ f }: { f: Finding }) {
  const { decisions, decide, undo } = useApprovals();
  const d = decisions[f.id];
  const edited = d?.decision === "edited" ? (d.after as { title?: string; severity?: string; note?: string }) : null;
  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState(f.title);
  const [severity, setSeverity] = useState<string>(f.severity);
  const [note, setNote] = useState("");
  const claims = f.claims.filter(Boolean);
  const before = { title: f.title, severity: f.severity };

  return (
    <Card className={`p-4 scroll-mt-20 ${d?.decision === "rejected" ? "opacity-60" : ""}`}>
      <div id={f.id} className="flex flex-wrap items-start gap-2">
        <span className="text-xs text-neutral-400 tabular-nums pt-0.5">{f.id}</span>
        <h3 className="font-medium flex-1 min-w-[16rem]">{edited?.title ?? f.title}</h3>
        <SeverityBadge s={edited?.severity ?? f.severity} />
        <DecisionBadge d={d} />
      </div>
      <div className="text-xs text-neutral-500 mt-1 flex flex-wrap gap-x-3">
        {f.clauses.map((c) => <span key={c.id}>{c.id} {c.title}</span>)}
        <span>· verdict: <b className="text-neutral-700">{f.verdict}</b></span>
        <span>· rule: {f.check}</span>
      </div>
      <p className="text-sm text-neutral-700 mt-2">{f.explanation}</p>

      <div className="grid md:grid-cols-2 gap-4 mt-3">
        <div className="bg-neutral-50 rounded-md p-3">
          <div className="text-[11px] uppercase tracking-wide text-neutral-500 mb-2">What the documents claim</div>
          {claims.length ? (
            <ul className="space-y-2">
              {claims.map((c) => c && (
                <li key={c.id} className="border-l-2 border-sky-300 pl-3">
                  <div className="text-xs text-neutral-500">
                    <span className="font-medium text-neutral-800">{c.source_file.split("/").pop()}</span> · {c.loc} · {c.id}
                  </div>
                  <div className="quote mt-0.5">“{c.quote}”</div>
                  {c.translation && <div className="text-xs text-neutral-500">EN (glossary, partial): {c.translation}</div>}
                  <div className="text-xs text-neutral-500 mt-0.5">{c.subject} · {c.predicate} = {claimText(c.value)}</div>
                </li>
              ))}
            </ul>
          ) : (
            <EvidenceList items={f.evidence_for} empty="No single document makes this claim: it is a gap found by a rule." />
          )}
          {claims.length > 0 && f.evidence_for.length > 0 && (
            <div className="mt-3"><div className="text-[11px] text-neutral-500 mb-1">Also saying so</div><EvidenceList items={f.evidence_for} /></div>
          )}
        </div>
        <div className="bg-red-50/40 rounded-md p-3">
          <div className="text-[11px] uppercase tracking-wide text-neutral-500 mb-2">What the evidence shows</div>
          <EvidenceList items={f.evidence_against} />
        </div>
      </div>
      {f.recommended_action && <p className="text-xs text-neutral-600 mt-3"><b>Suggested action:</b> {f.recommended_action}</p>}
      {edited?.note && <p className="text-xs text-sky-800 mt-1"><b>Reviewer note:</b> {edited.note}</p>}

      <div className="flex flex-wrap gap-2 mt-3 items-center">
        <button onClick={() => decide(f.id, "approved", before, { ...before, decision: "approved" })}
                className="text-sm px-3 py-1.5 rounded-md bg-emerald-700 text-white hover:bg-emerald-800">Approve</button>
        <button onClick={() => setEditing((x) => !x)}
                className="text-sm px-3 py-1.5 rounded-md border border-neutral-300 hover:bg-neutral-50">Edit</button>
        <button onClick={() => decide(f.id, "rejected", before, { decision: "rejected" })}
                className="text-sm px-3 py-1.5 rounded-md border border-neutral-300 hover:bg-neutral-50">Reject</button>
        {d && <button onClick={() => undo(f.id)} className="text-xs text-neutral-500 hover:underline ml-1">Undo</button>}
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
            <button onClick={() => { decide(f.id, "edited", before, { title, severity, note }); setEditing(false); }}
                    className="text-sm px-3 py-1.5 rounded-md bg-neutral-900 text-white">Save edit</button>
          </div>
        </div>
      )}
    </Card>
  );
}

export default function FindingsBrowser({ findings, verified }: { findings: Finding[]; verified: Verified[] }) {
  const [sev, setSev] = useState<string>("all");
  const [clause, setClause] = useState<string>("all");
  const [q, setQ] = useState("");
  const [show, setShow] = useState<"open" | "all">("all");
  const { decisions, log, clearAll } = useApprovals();
  const clauses = useMemo(() => [...new Set(findings.flatMap((f) => f.clauses.map((c) => c.id)))].sort((a, b) =>
    a.localeCompare(b, undefined, { numeric: true })), [findings]);
  const list = findings.filter((f) =>
    (sev === "all" || f.severity === sev) &&
    (clause === "all" || f.clauses.some((c) => c.id === clause)) &&
    (show === "all" || !decisions[f.id]) &&
    (!q || JSON.stringify(f).toLowerCase().includes(q.toLowerCase())));

  return (
    <div className="grid lg:grid-cols-[1fr_18rem] gap-4 items-start">
      <div className="space-y-3">
        <Card className="p-3 flex flex-wrap gap-2 items-center text-sm sticky top-0 z-10">
          <select value={sev} onChange={(e) => setSev(e.target.value)} className="border border-neutral-300 rounded px-2 py-1">
            <option value="all">All severities</option>
            {SEVS.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
          <select value={clause} onChange={(e) => setClause(e.target.value)} className="border border-neutral-300 rounded px-2 py-1">
            <option value="all">All clauses</option>
            {clauses.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
          <select value={show} onChange={(e) => setShow(e.target.value as "open" | "all")} className="border border-neutral-300 rounded px-2 py-1">
            <option value="all">All findings</option>
            <option value="open">Not yet reviewed</option>
          </select>
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search (e.g. AV-CAL-006)"
                 className="border border-neutral-300 rounded px-2 py-1 flex-1 min-w-[10rem]" />
          <span className="text-xs text-neutral-500">{list.length} shown</span>
        </Card>
        {list.map((f) => <FindingCard key={f.id} f={f} />)}

        <h2 className="font-medium pt-4">Claims that check out ({verified.length})</h2>
        <p className="text-sm text-neutral-600 -mt-2">Tracer marks true claims too: these were recounted or matched against primary records.</p>
        {verified.map((v) => (
          <Card key={v.id} className="p-4">
            <div className="flex gap-2 items-start">
              <span className="text-xs text-neutral-400 pt-0.5">{v.id}</span>
              <h3 className="font-medium flex-1">{v.title}</h3>
              <span className="text-[11px] px-2 py-0.5 rounded border bg-emerald-50 text-emerald-800 border-emerald-200">supported</span>
            </div>
            <div className="grid md:grid-cols-2 gap-4 mt-2">
              <div className="bg-neutral-50 rounded-md p-3">
                <div className="text-[11px] uppercase tracking-wide text-neutral-500 mb-2">Claim</div>
                {v.claims.filter(Boolean).map((c) => c && (
                  <div key={c.id}><div className="text-xs text-neutral-500">{c.source_file.split("/").pop()} · {c.loc}</div><div className="quote">“{c.quote}”</div></div>
                ))}
              </div>
              <div className="bg-emerald-50/40 rounded-md p-3">
                <div className="text-[11px] uppercase tracking-wide text-neutral-500 mb-2">Evidence</div>
                <EvidenceList items={v.evidence_for.slice(0, 4)} />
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
  );
}
