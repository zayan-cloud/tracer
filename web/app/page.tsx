import Link from "next/link";
import { coverage, findings, findingsSummary, readiness, trails, verified, blasts, fileName } from "@/lib/data";
import { Card, SeverityBadge, Stat } from "@/components/ui";
import HumanVerified from "@/components/HumanVerified";

function Floor({ n, title, lines }: { n: number; title: string; lines: string[] }) {
  return (
    <div className="flex-1 bg-neutral-50 border border-neutral-200 rounded-lg p-4">
      <div className="text-[11px] uppercase tracking-wide text-neutral-500">Floor {n}</div>
      <div className="font-medium mt-0.5">{title}</div>
      <ul className="text-xs text-neutral-600 mt-2 space-y-1 list-disc pl-4">
        {lines.map((l) => <li key={l}>{l}</li>)}
      </ul>
    </div>
  );
}

export default function Overview() {
  const sev = findingsSummary.by_severity;
  const top = findings.filter((f) => f.severity === "major").slice(0, 8);
  const trail = trails.find((t) => t.hops.length > 2);
  const skippedPrivacy = coverage.skipped.privacy ?? 0;
  const statusCount = readiness.clauses.reduce<Record<string, number>>((a, c) => ({ ...a, [c.status]: (a[c.status] ?? 0) + 1 }), {});
  return (
    <div className="space-y-6">
      <section>
        <h1 className="text-2xl font-semibold tracking-tight">ISO 9001 readiness that doesn’t believe the paperwork</h1>
        <p className="text-sm text-neutral-600 mt-1 max-w-3xl">
          Tracer read all {coverage.total_files} files in the data room, turned what documents say about the quality
          system into claims, and checked each claim against primary evidence: certificates, logs, travellers, emails,
          photos. Contradictions and confirmations are shown side by side, and a person decides on every one.
        </p>
      </section>

      <section className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <Stat label="AI-estimated readiness" value={`${readiness.ai_estimated_pct}%`}
              sub={`${statusCount.Met ?? 0} met · ${statusCount.Partly ?? 0} partly · ${statusCount.Missing ?? 0} missing`} />
        <Card className="p-4"><HumanVerified clauses={readiness.clauses} /></Card>
        <Stat label="Findings (proposed)" value={findingsSummary.findings}
              sub={<span><b className="text-red-700">{sev.major ?? 0} major</b> · {sev.minor ?? 0} minor · {sev.observation ?? 0} obs.</span>} />
        <Stat label="Claims that check out" value={verified.length} sub="supported by primary records" />
      </section>

      <section className="grid md:grid-cols-3 gap-4">
        <Card className="md:col-span-2 p-4">
          <div className="flex items-center justify-between">
            <h2 className="font-medium">Top findings</h2>
            <Link href="/findings" className="text-sm text-neutral-600 hover:underline">All {findings.length} →</Link>
          </div>
          <ul className="mt-3 divide-y divide-neutral-100">
            {top.map((f) => (
              <li key={f.id} className="py-2 flex items-start gap-3">
                <span className="text-xs text-neutral-400 w-12 shrink-0 pt-0.5 tabular-nums">{f.id}</span>
                <Link href={`/findings#${f.id}`} className="text-sm flex-1 hover:underline">{f.title}</Link>
                <span className="text-xs text-neutral-500 shrink-0">{f.clauses.map((c) => c.id).join(", ")}</span>
                <SeverityBadge s={f.severity} />
              </li>
            ))}
          </ul>
        </Card>
        <div className="space-y-4">
          {trail && (
            <Card className="p-4">
              <h2 className="font-medium">Auditor trail</h2>
              <p className="text-xs text-neutral-600 mt-1">
                Complaint → NCR → traveller → oven log → calibration → investigation, for job {trail.job}.
              </p>
              <div className="flex gap-1 mt-3">
                {trail.hops.map((h, i) => (
                  <span key={i} title={h.title}
                        className={`h-2 flex-1 rounded ${h.status === "red" ? "bg-red-600" : h.status === "amber" ? "bg-amber-500" : "bg-emerald-600"}`} />
                ))}
              </div>
              <Link href={`/trails/${trail.id}`} className="text-sm text-neutral-700 hover:underline mt-3 inline-block">Walk the trail →</Link>
              <div className="text-xs text-neutral-500 mt-2">{blasts.length} blast-radius results</div>
            </Card>
          )}
          <Card className="p-4">
            <h2 className="font-medium">Data room coverage</h2>
            <ul className="text-sm mt-2 space-y-1">
              <li><b>{coverage.parsed}</b> of {coverage.total_files} files read ({coverage.parsed_ocr} by local OCR)</li>
              <li><b>{coverage.ocr_no_text}</b> photos for a person to look at</li>
              <li><b>{Object.values(coverage.skipped).reduce((a, b) => a + b, 0)}</b> skipped on purpose ({skippedPrivacy} for privacy)</li>
              <li><b>{coverage.errors}</b> files failed to parse</li>
            </ul>
            <Link href="/documents" className="text-sm text-neutral-700 hover:underline mt-2 inline-block">Documents →</Link>
          </Card>
        </div>
      </section>

      <section>
        <h2 className="font-medium mb-2">How it works</h2>
        <div className="flex flex-col md:flex-row gap-3 items-stretch">
          <Floor n={1} title="Crawler (local)" lines={["Hashes, classifies and reads every file as-is", "Local OCR for scans and photos", "Privacy gate: sensitive and junk files never opened", "Document control: versions, duplicates, numbering"]} />
          <div className="hidden md:flex items-center text-neutral-400">→</div>
          <Floor n={2} title="Engine (rules)" lines={["Facts + claims with file, page and quote", "Checks: supported / contradicted / unverifiable", "Auditor trails and blast radius", "Readiness derived from evidence"]} />
          <div className="hidden md:flex items-center text-neutral-400">→</div>
          <Floor n={3} title="This website" lines={["Reads derived JSON only, no database", "Claim and evidence side by side", "Approve / edit / reject, with a log", "AI-estimated vs human-verified readiness"]} />
        </div>
        <p className="text-xs text-neutral-500 mt-2">
          Example: <span className="quote">{fileName("06_Quality/Records/NCR_CAR/CAR-26-011_Harrowgate_audit.docx")}</span> says
          equipment was quarantined; the inspection report two months later shows the same torque wrench in use.
        </p>
      </section>
    </div>
  );
}
