import Link from "next/link";
import { coverage, equipment, findings, findingsSummary, readiness, trails, verified, blasts, type Finding, type Hop } from "@/lib/data";
import { Card, Legend, SeverityBadge, Stat } from "@/components/ui";
import { EQ_COLOR, StatusDonut } from "@/components/Equipment";
import HumanVerified from "@/components/HumanVerified";

// Presentation only: show one strong example per kind of problem, majors first.
const SHOWCASE = [
  /certificate is on file/i,      // register claim with no certificate behind it
  /design \(8\.3\)/i,             // scope exclusion contradicted by a quote
  "TRAIL",                        // oven-log gap on the complaint trail
  /quarantined/i,                 // containment claim contradicted by later inspection
  /CAR-.*root cause/i,            // corrective action left blank
  /expired/i,                     // supplier certificate expired but listed valid
  /deadline/i,                    // customer deadline passed
  /management review/i,           // required record missing
] as const;

type Item = { key: string; title: string; href: string; tag: string; severity: string };

function hopLabel(h: Hop): string {
  if (h.type === "process_log") {
    const m = h.title.match(/^([A-Za-z]+)[_ -]Log/i);
    return m ? `${m[1][0].toUpperCase()}${m[1].slice(1).toLowerCase()} log` : "Process log";
  }
  return ({ complaint: "Complaint", ncr: "NCR", traveller: "Traveller", calibration: "Calibration",
            investigation: "Investigation", later_signal: "Later report" } as Record<string, string>)[h.type] ?? h.type;
}

function topItems(): Item[] {
  const trail = trails.find((t) => t.hops.some((h) => h.type === "process_log"));
  const log = trail?.hops.find((h) => h.type === "process_log" && h.status === "red");
  const used = new Set<string>();
  const out: Item[] = [];
  const fromFinding = (f: Finding): Item => ({ key: f.id, title: f.title, href: `/findings#${f.id}`,
    tag: f.clauses.map((c) => c.id).join(", "), severity: f.severity });
  for (const rule of SHOWCASE) {
    if (rule === "TRAIL") {
      if (trail && log) out.push({ key: trail.id, title: `Job ${trail.job}: ${log.issues[0]}`, href: `/trails/${trail.id}`, tag: "trail", severity: "major" });
      continue;
    }
    const f = findings.find((x) => !used.has(x.id) && !used.has(x.check + x.title.slice(0, 12)) && rule.test(x.title));
    if (f) { used.add(f.id); out.push(fromFinding(f)); }
  }
  return out.slice(0, 8);
}

function Step({ n, title, text }: { n: number; title: string; text: string }) {
  return (
    <div className="flex-1 bg-white border border-neutral-200 rounded-lg p-4 flex gap-3">
      <span className="w-7 h-7 rounded-full bg-neutral-900 text-white text-sm flex items-center justify-center shrink-0">{n}</span>
      <div>
        <div className="font-medium">{title}</div>
        <p className="text-sm text-neutral-600 mt-0.5">{text}</p>
      </div>
    </div>
  );
}

export default function Overview() {
  const sev = findingsSummary.by_severity;
  const items = topItems();
  const trail = trails.find((t) => t.hops.length > 2);
  // The complaint and NCR report the problem; the chain "breaks" at the first record that is missing or contradicts.
  const breakAt = trail ? trail.hops.findIndex((h) => h.status === "red" && !["complaint", "ncr"].includes(h.type)) : -1;
  const skippedPrivacy = coverage.skipped.privacy ?? 0;
  const statusCount = readiness.clauses.reduce<Record<string, number>>((a, c) => ({ ...a, [c.status]: (a[c.status] ?? 0) + 1 }), {});
  return (
    <div className="space-y-6">
      <section>
        <h1 className="text-2xl font-semibold tracking-tight">ISO 9001 readiness that doesn’t believe the paperwork</h1>
        <p className="text-sm text-neutral-600 mt-1 max-w-3xl">
          Tracer read {coverage.parsed} of the {coverage.total_files} files in the data room, turned what documents say about the quality
          system into claims, and checked each claim against primary evidence: certificates, logs, travellers, emails,
          photos. Contradictions and confirmations are shown side by side, and a person decides on every one.
        </p>
      </section>

      <section className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <Stat label="Estimated readiness (rule-based)" value={`${readiness.ai_estimated_pct}%`}
              sub={`${statusCount.Met ?? 0} met · ${statusCount.Partly ?? 0} partly · ${statusCount.Missing ?? 0} missing`} />
        <Card className="p-4"><HumanVerified clauses={readiness.clauses} aiPct={readiness.ai_estimated_pct} /></Card>
        <Stat label="Findings (proposed)" value={findingsSummary.findings}
              sub={<span><b className="text-red-700">{sev.major ?? 0} major</b> · {sev.minor ?? 0} minor · {sev.observation ?? 0} obs.</span>} />
        <Stat label="Claims that check out" value={verified.length} sub="supported by primary records" />
      </section>

      <section className="grid lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 space-y-4 min-w-0">
        <Card className="p-4">
          <div className="flex items-center justify-between gap-2">
            <h2 className="font-medium">Top findings</h2>
            <Link href="/findings" className="text-sm text-neutral-600 hover:underline shrink-0">All {findings.length} →</Link>
          </div>
          <p className="text-xs text-neutral-500 mt-0.5">One example of each kind of problem Tracer caught.</p>
          <ul className="mt-2 divide-y divide-neutral-100">
            {items.map((f) => (
              <li key={f.key} className="py-2.5 flex flex-wrap sm:flex-nowrap items-start gap-x-3 gap-y-1">
                <Link href={f.href} className="text-sm flex-1 min-w-0 basis-full sm:basis-auto hover:underline">{f.title}</Link>
                <span className="text-xs text-neutral-500 shrink-0 sm:pt-0.5">{f.tag}</span>
                <SeverityBadge s={f.severity} />
              </li>
            ))}
          </ul>
        </Card>
        <Card className="p-4">
          <div className="flex items-center justify-between gap-2">
            <h2 className="font-medium">Data room coverage</h2>
            <Link href="/documents" className="text-sm text-neutral-600 hover:underline shrink-0">Documents →</Link>
          </div>
          <dl className="grid grid-cols-2 sm:grid-cols-4 gap-3 mt-3">
            {[
              [`${coverage.parsed}`, `of ${coverage.total_files} files read (${coverage.parsed_ocr} by local OCR)`],
              [`${coverage.ocr_no_text}`, "photos for a person to look at"],
              [`${Object.values(coverage.skipped).reduce((a, b) => a + b, 0)}`, `skipped on purpose (${skippedPrivacy} for privacy)`],
              [`${coverage.errors}`, "files failed to parse"],
            ].map(([v, l]) => (
              <div key={l} className="min-w-0">
                <dt className="text-xl font-semibold tabular-nums">{v}</dt>
                <dd className="text-xs text-neutral-600 mt-0.5">{l}</dd>
              </div>
            ))}
          </dl>
        </Card>
        </div>
        <div className="space-y-4 min-w-0">
          {trail && (
            <Card className="p-4">
              <h2 className="font-medium">Auditor trail: job {trail.job}</h2>
              <p className="text-xs text-neutral-600 mt-1">Following customer complaint {trail.id.replace("TRAIL-", "")} record by record.</p>
              {/* Equal columns always fit the card; labels alternate above/below so each can use two columns of width. */}
              <ol className="grid gap-1 mt-3" style={{ gridTemplateColumns: `repeat(${trail.hops.length}, minmax(0, 1fr))` }}>
                {trail.hops.map((h, i) => {
                  const edge = i === 0 ? "left-0" : i === trail.hops.length - 1 ? "right-0" : "left-1/2 -translate-x-1/2";
                  const label = (pos: string) => (
                    <span className={`absolute ${pos} ${edge} whitespace-nowrap text-[10px] leading-none ${i === breakAt ? "text-red-700 font-semibold" : "text-neutral-500"}`}>
                      {hopLabel(h)}
                    </span>
                  );
                  return (
                    <li key={i} className="min-w-0" title={`${hopLabel(h)}: ${h.title}`}>
                      <div className="relative h-4">{i % 2 === 0 && label("bottom-1")}</div>
                      <div className={`h-2 rounded ${h.status === "red" ? "bg-red-600" : h.status === "amber" ? "bg-amber-500" : "bg-emerald-600"} ${i === breakAt ? "ring-2 ring-offset-1 ring-red-600" : ""}`} />
                      <div className="relative h-4">{i % 2 === 1 && label("top-1")}</div>
                    </li>
                  );
                })}
              </ol>
              <Legend className="mt-2" items={[["red", "missing or contradicts"], ["amber", "partial"], ["green", "checks out"]]} />
              {breakAt > 0 && (
                <p className="text-xs mt-2 text-neutral-700">
                  <b className="text-red-700">Breaks at {hopLabel(trail.hops[breakAt])}:</b> {trail.hops[breakAt].issues[0]}
                </p>
              )}
              <Link href={`/trails/${trail.id}`} className="text-sm text-neutral-700 hover:underline mt-2 inline-block">Walk the trail →</Link>
              <div className="text-xs text-neutral-500 mt-1">{blasts.length} blast-radius results</div>
            </Card>
          )}
          <Card className="p-4">
            <div className="flex items-center justify-between gap-2">
              <h2 className="font-medium">Equipment</h2>
              <Link href="/equipment" className="text-sm text-neutral-600 hover:underline shrink-0">Details →</Link>
            </div>
            <div className="flex items-center gap-4 mt-3">
              <StatusDonut counts={equipment.counts} size={112} legend={false} />
              <div className="min-w-0">
                <div className="text-3xl font-semibold tabular-nums text-red-700 leading-none">{equipment.counts.overdue + equipment.counts.never}
                  <span className="text-sm font-medium text-neutral-500"> / {equipment.counts.overdue + equipment.counts.due_soon + equipment.counts.ok + equipment.counts.never}</span></div>
                <div className="text-xs text-red-800 font-medium mt-1">instruments overdue or never calibrated</div>
              </div>
            </div>
            <Legend className="mt-3" items={[["red", `${equipment.counts.overdue} overdue`], ["amber", `${equipment.counts.due_soon} due ≤30 d`], ["green", `${equipment.counts.ok} OK`], ["grey", `${equipment.counts.never} never calibrated`]]} />
            <div className="text-[11px] uppercase tracking-wide text-neutral-500 mt-3 mb-1">Fix first</div>
            <ol className="space-y-1.5">
              {equipment.instruments.filter((i) => i.rank && i.rank <= 3).map((i) => (
                <li key={i.id}>
                  <Link href={`/equipment#${i.id}`} className="flex gap-2 items-start text-sm hover:underline">
                    <span className="text-xs font-semibold text-white rounded-full w-5 h-5 flex items-center justify-center shrink-0"
                          style={{ background: EQ_COLOR[i.status] }}>{i.rank}</span>
                    <span className="min-w-0"><b>{i.id}</b> <span className="text-neutral-500">{i.name}</span>
                      <span className="block text-xs text-neutral-600">{i.why.split(" · ").slice(0, 2).join(" · ")}</span></span>
                  </Link>
                </li>
              ))}
            </ol>
          </Card>
        </div>
      </section>

      <section>
        <h2 className="font-medium mb-2">How it works</h2>
        <div className="flex flex-col md:flex-row gap-3 items-stretch">
          <Step n={1} title="Read" text="Every file, as it is: PDFs, scans, photos, spreadsheets, emails, French. Each fact keeps its exact source and location." />
          <Step n={2} title="Check" text="Each claim a document makes is tested against the primary record and marked supported or contradicted." />
          <Step n={3} title="Approve" text="A person decides on every finding. Nothing counts until they do, and every decision is logged." />
        </div>
      </section>
    </div>
  );
}
