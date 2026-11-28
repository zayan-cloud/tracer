import { findings, readiness, verified } from "@/lib/data";
import FindingsBrowser from "@/components/FindingsBrowser";

export default function FindingsPage() {
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Findings</h1>
        <p className="text-sm text-neutral-600 mt-1 max-w-3xl">
          Each finding shows what a document claims next to what the primary evidence shows. All are proposed by
          rules; a person approves, edits or rejects each one, and every decision is logged.
        </p>
      </div>
      <FindingsBrowser findings={findings} verified={verified} clauses={readiness.clauses} aiPct={readiness.ai_estimated_pct} />
    </div>
  );
}
