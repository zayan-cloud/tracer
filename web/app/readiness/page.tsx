import { findings, readiness } from "@/lib/data";
import ReadinessMap from "@/components/ReadinessMap";

export default function ReadinessPage() {
  const mini = Object.fromEntries(findings.map((f) => [f.id, { id: f.id, title: f.title, severity: f.severity }]));
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Readiness map: ISO 9001:2015 clauses 4–10</h1>
        <p className="text-sm text-neutral-600 mt-1 max-w-3xl">
          Derived from the evidence and findings, not from what the manual says. Click a clause for its evidence and open
          findings, then confirm or change its status. Only confirmed clauses count towards human-verified readiness.
        </p>
      </div>
      <ReadinessMap clauses={readiness.clauses} findings={mini} aiPct={readiness.ai_estimated_pct} method={readiness.method} />
    </div>
  );
}
