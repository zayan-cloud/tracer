"use client";
import { useApprovals } from "@/lib/approvals";
import type { Clause } from "@/lib/data";

const score = (s: string) => (s === "Met" ? 1 : s === "Partly" ? 0.5 : 0);

/** Human-verified readiness: only clauses a person has confirmed count. */
export function humanPct(clauses: Clause[], decisions: Record<string, { after: Record<string, unknown> | null }>) {
  const top = clauses.filter((c) => c.id.split(".").length <= 2);
  const sum = top.reduce((acc, c) => {
    const d = decisions[`clause:${c.id}`];
    if (!d) return acc;
    const st = (d.after?.status as string) || c.status;
    return acc + score(st);
  }, 0);
  const confirmed = top.filter((c) => decisions[`clause:${c.id}`]).length;
  return { pct: Math.round((1000 * sum) / top.length) / 10, confirmed, total: top.length };
}

export default function HumanVerified({ clauses }: { clauses: Clause[] }) {
  const { decisions, ready, log } = useApprovals();
  const h = humanPct(clauses, decisions);
  const reviewedFindings = Object.keys(decisions).filter((k) => k.startsWith("F-")).length;
  return (
    <div>
      <div className="text-xs text-neutral-500">Human-verified readiness</div>
      <div className="text-2xl font-semibold mt-1 tabular-nums">{ready ? `${h.pct}%` : "–"}</div>
      <div className="text-xs text-neutral-500 mt-1">
        {ready ? `${h.confirmed} of ${h.total} clauses confirmed · ${reviewedFindings} findings reviewed · ${log.length} log entries` : "loading…"}
      </div>
    </div>
  );
}
