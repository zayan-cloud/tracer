"use client";
import Link from "next/link";
import { useRef, useState } from "react";
import type { Clause } from "@/lib/data";
import { readApprovals, useApprovals } from "@/lib/approvals";
import { Card, SeverityBadge, STATUS_STYLE } from "@/components/ui";
import { humanPct } from "@/components/HumanVerified";
import { ReviewerDialog } from "@/components/FindingsBrowser";

const GROUPS: Record<string, string> = {
  "4": "Context", "5": "Leadership", "6": "Planning", "7": "Support", "8": "Operation", "9": "Performance evaluation", "10": "Improvement",
};

type MiniFinding = { id: string; title: string; severity: string };

export default function ReadinessMap({ clauses, findings, aiPct, method }: {
  clauses: Clause[]; findings: Record<string, MiniFinding>; aiPct: number; method: string;
}) {
  const [sel, setSel] = useState<string>("7.1.5");
  const { decisions, decide, undo, ready, setReviewer } = useApprovals();
  const [askName, setAskName] = useState<null | (() => void)>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const confirmClause = (id: string, from: string, to: string) => {
    const act = () => decide(`clause:${id}`, "confirmed", { status: from }, { status: to });
    if (readApprovals().reviewer.trim()) act();
    else setAskName(() => act);
  };
  const c = clauses.find((x) => x.id === sel)!;
  const d = decisions[`clause:${sel}`];
  const [choice, setChoice] = useState<string>("");
  const h = humanPct(clauses, decisions);
  const groups = Object.keys(GROUPS);

  return (
    <div className="grid lg:grid-cols-[1fr_24rem] gap-4 items-start">
      <div className="space-y-3">
        <div className="flex gap-6 text-sm">
          <div><span className="text-neutral-500">Rule-based estimate</span> <b className="tabular-nums">{aiPct}%</b></div>
          <div><span className="text-neutral-500">Human-verified</span> <b className="tabular-nums">{ready ? h.pct : 0}%</b>
            <span className="text-neutral-500 text-xs"> ({h.confirmed}/{h.total} clauses verified)</span></div>
        </div>
        <p className="text-xs text-neutral-500">{method}</p>
        {groups.map((g) => (
          <div key={g}>
            <div className="text-[11px] uppercase tracking-wide text-neutral-500 mb-1">{g} · {GROUPS[g]}</div>
            <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-2">
              {clauses.filter((x) => x.id.split(".")[0] === g).map((x) => {
                const hd = decisions[`clause:${x.id}`];
                const st = (hd?.after?.status as string) || x.status;
                return (
                  <button key={x.id} onClick={() => { setSel(x.id); setChoice(""); if (window.innerWidth < 1024) setTimeout(() => panelRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 0); }}
                          className={`text-left rounded-md p-2 ${STATUS_STYLE[st]} ${sel === x.id ? "ring-2 ring-offset-2 ring-neutral-800" : ""}`}>
                    <div className="text-xs font-semibold tabular-nums">{x.id} {hd ? "✓" : ""}</div>
                    <div className="text-[11px] leading-tight line-clamp-2 opacity-90">{x.title}</div>
                  </button>
                );
              })}
            </div>
          </div>
        ))}
        <div className="flex gap-3 text-xs text-neutral-600 pt-1">
          <span><span className="inline-block w-3 h-3 rounded-sm bg-emerald-600 align-middle" /> Met</span>
          <span><span className="inline-block w-3 h-3 rounded-sm bg-amber-500 align-middle" /> Partly</span>
          <span><span className="inline-block w-3 h-3 rounded-sm bg-red-600 align-middle" /> Missing</span>
          <span>✓ confirmed by a person</span>
        </div>
      </div>

      <div ref={panelRef} className="scroll-mt-4 lg:sticky lg:top-4"><Card className="p-4 space-y-3">
        <div>
          <div className="text-xs text-neutral-500">Clause {c.id}</div>
          <h2 className="font-medium">{c.title}</h2>
          <p className="text-sm text-neutral-600 mt-1">{c.summary}</p>
        </div>
        <div className="text-sm">
          <span className={`text-xs px-2 py-0.5 rounded ${STATUS_STYLE[c.status]}`}>Estimate: {c.status}</span>
          <p className="text-xs text-neutral-600 mt-1">{c.why}</p>
        </div>
        <div>
          <div className="text-[11px] uppercase tracking-wide text-neutral-500 mb-1">Open findings ({c.findings.length})</div>
          <ul className="space-y-1">
            {c.findings.map((id) => findings[id] && (
              <li key={id} className="text-sm flex gap-2 items-start">
                <SeverityBadge s={findings[id].severity} />
                <Link href={`/findings#${id}`} className="hover:underline flex-1">{findings[id].title}</Link>
              </li>
            ))}
            {c.findings.length === 0 && <li className="text-xs text-neutral-400">None</li>}
          </ul>
        </div>
        <div>
          <div className="text-[11px] uppercase tracking-wide text-neutral-500 mb-1">Evidence documents ({c.evidence.length})</div>
          <ul className="text-xs text-neutral-700 space-y-0.5">
            {c.evidence.map((e) => <li key={e.path} className="break-all">{e.path.split("/").pop()} <span className="text-neutral-400">· {e.subtype}</span></li>)}
            {c.evidence.length === 0 && <li className="text-neutral-400">No documents of the expected kind</li>}
          </ul>
        </div>
        <div className="border-t border-neutral-100 pt-3">
          <div className="text-[11px] uppercase tracking-wide text-neutral-500 mb-1">Human decision</div>
          {d ? (
            <div className="text-sm">
              Confirmed as <b>{String(d.after?.status)}</b> by {d.by}
              <button onClick={() => undo(`clause:${c.id}`)} className="text-xs text-neutral-500 hover:underline ml-2">Undo</button>
            </div>
          ) : (
            <div className="flex gap-2 items-center">
              <select value={choice || c.status} onChange={(e) => setChoice(e.target.value)} className="border border-neutral-300 rounded px-2 py-1 text-sm">
                {["Met", "Partly", "Missing"].map((s) => <option key={s}>{s}</option>)}
              </select>
              <button onClick={() => confirmClause(c.id, c.status, choice || c.status)}
                      className="text-sm px-3 py-1.5 rounded-md bg-neutral-900 text-white">Confirm</button>
            </div>
          )}
        </div>
      </Card></div>
      {askName && (
        <ReviewerDialog onCancel={() => setAskName(null)}
                        onSave={(name) => { setReviewer(name); const act = askName; setAskName(null); setTimeout(act, 0); }} />
      )}
    </div>
  );
}
