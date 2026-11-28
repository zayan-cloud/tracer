"use client";
import { useState } from "react";
import type { Hop } from "@/lib/data";
import { Card, EvidenceList, Legend } from "@/components/ui";

const DOT: Record<string, string> = { red: "bg-red-600", amber: "bg-amber-500", green: "bg-emerald-600" };
const RING: Record<string, string> = { red: "border-red-300", amber: "border-amber-300", green: "border-emerald-300" };
const LABEL: Record<string, string> = {
  complaint: "Complaint", ncr: "NCR", traveller: "Traveller", process_log: "Process log",
  calibration: "Calibration", investigation: "Investigation", later_signal: "Later signal",
};

export default function TrailChain({ hops }: { hops: Hop[] }) {
  const [sel, setSel] = useState(() => Math.max(0, hops.findIndex((h) => h.type === "process_log")));
  const h = hops[sel];
  return (
    <div className="space-y-3">
      <Legend items={[["red", "record missing or contradicts"], ["amber", "partial or unclear"], ["green", "record checks out"]]} />
      <div className="overflow-x-auto pb-2">
        <ol className="flex items-stretch gap-2 min-w-max">
          {hops.map((x, i) => (
            <li key={i} className="flex items-center gap-2">
              <button onClick={() => setSel(i)}
                      className={`text-left w-40 rounded-lg border-2 p-3 bg-white transition ${i === sel ? RING[x.status] + " shadow-sm" : "border-neutral-200 hover:border-neutral-300"}`}>
                <div className="flex items-center gap-2">
                  <span className={`w-2.5 h-2.5 rounded-full ${DOT[x.status]}`} />
                  <span className="text-[11px] uppercase tracking-wide text-neutral-500">{LABEL[x.type] ?? x.type}</span>
                </div>
                <div className="text-sm mt-1 line-clamp-2">{x.title}</div>
                {x.date && <div className="text-xs text-neutral-500 mt-1 tabular-nums">{x.date}</div>}
                {x.issues.length > 0 && <div className="text-xs text-neutral-500 mt-1">{x.issues.length} issue(s)</div>}
              </button>
              {i < hops.length - 1 && <span className="text-neutral-300">→</span>}
            </li>
          ))}
        </ol>
      </div>
      {h && (
        <Card className="p-4">
          <div className="flex items-center gap-2">
            <span className={`w-2.5 h-2.5 rounded-full ${DOT[h.status]}`} />
            <h3 className="font-medium">{h.title}</h3>
          </div>
          {h.issues.length > 0 ? (
            <ul className="mt-2 text-sm text-neutral-800 list-disc pl-5 space-y-1">{h.issues.map((i) => <li key={i}>{i}</li>)}</ul>
          ) : <p className="text-sm text-neutral-500 mt-2">No issues found at this step.</p>}
          <div className="text-[11px] uppercase tracking-wide text-neutral-500 mt-4 mb-2">Source quotes</div>
          <EvidenceList items={h.evidence} />
        </Card>
      )}
    </div>
  );
}
