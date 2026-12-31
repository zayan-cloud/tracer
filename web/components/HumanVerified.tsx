"use client";
import { useApprovals } from "@/lib/approvals";
import type { Clause } from "@/lib/data";

const score = (s: string) => (s === "Met" ? 1 : s === "Partly" ? 0.5 : 0);
type Decisions = Record<string, { after: Record<string, unknown> | null }>;

/**
 * Human-verified readiness. A clause counts once a person has either confirmed it on the
 * readiness map, or reviewed every finding raised against it. It then scores its status
 * (Met 1, Partly 0.5, Missing 0). Confirming a gap verifies the clause but adds no points.
 */
export function humanPct(clauses: Clause[], decisions: Decisions) {
  const top = clauses.filter((c) => c.id.split(".").length <= 2);
  let sum = 0;
  const verified: string[] = [];
  for (const c of top) {
    const confirmed = decisions[`clause:${c.id}`];
    const allReviewed = c.findings.length > 0 && c.findings.every((f) => decisions[f]);
    if (!confirmed && !allReviewed) continue;
    verified.push(c.id);
    sum += score((confirmed?.after?.status as string) || c.status);
  }
  return { pct: Math.round((1000 * sum) / top.length) / 10, confirmed: verified.length, total: top.length, verified };
}

export default function HumanVerified({ clauses, aiPct }: { clauses: Clause[]; aiPct?: number }) {
  const { decisions, ready } = useApprovals();
  const h = humanPct(clauses, decisions);
  const reviewedFindings = Object.keys(decisions).filter((k) => k.startsWith("F-")).length;
  return (
    <div>
      <div className="text-xs text-neutral-500">Human-verified readiness</div>
      <div className="text-2xl font-semibold mt-1 tabular-nums">{ready ? `${h.pct}%` : "–"}</div>
      {aiPct !== undefined && (
        <div className="h-1.5 bg-neutral-100 rounded mt-2 overflow-hidden" title={`Rule-based estimate ${aiPct}%`}>
          <div className="h-full bg-emerald-600 transition-all duration-500" style={{ width: `${Math.min(100, (100 * (ready ? h.pct : 0)) / Math.max(aiPct, 1))}%` }} />
        </div>
      )}
      <div className="text-xs text-neutral-500 mt-1">
        {ready ? `${h.confirmed} of ${h.total} clauses verified · ${reviewedFindings} findings reviewed` : "loading…"}
      </div>
    </div>
  );
}
