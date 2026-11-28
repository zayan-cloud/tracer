import Link from "next/link";
import { actions, fileName } from "@/lib/data";
import { Card, Legend, SeverityBadge, TONE } from "@/components/ui";
import { DraftStatus } from "@/components/DraftView";

export default function ActionsPage() {
  const { plan, workstreams, drafts, method } = actions;
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Action plan: what to fix, in what order</h1>
        <p className="text-sm text-neutral-600 mt-1 max-w-3xl">
          Every finding is grouped into a workstream and ranked by a visible rule. Dates come from Avonbrook&apos;s own
          plan; owners are suggested roles. The two overdue customer responses are drafted from the records, and each
          stays a draft until a person approves it.
        </p>
      </div>

      {plan && (
        <Card className="p-4">
          <h2 className="font-medium">Critical path to certification</h2>
          <p className="text-xs text-neutral-500 mt-0.5">The company&apos;s own plan, quoted from {fileName(plan.source.source_file)}, {plan.source.loc}.</p>
          <ol className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-[repeat(var(--n),minmax(0,1fr))]" style={{ ["--n" as string]: plan.steps.length }}>
            {plan.steps.map((s) => {
              const ws = workstreams.filter((w) => w.plan_step === s.n);
              const last = s.n === plan.steps.length;
              return (
                <li key={s.n} className={`rounded-lg border p-3 min-w-0 ${last ? "border-neutral-900 bg-neutral-900 text-white" : "border-neutral-200 bg-neutral-50"}`}>
                  <div className={`text-[11px] uppercase tracking-wide ${last ? "text-neutral-300" : "text-neutral-500"}`}>Step {s.n}</div>
                  <div className="text-sm font-medium mt-0.5 first-letter:uppercase">{s.text}</div>
                  {ws.map((w) => (
                    <a key={w.id} href={`#${w.id}`} className={`block text-xs mt-1 hover:underline ${last ? "text-neutral-300" : "text-neutral-600"}`}>#{w.rank} {w.title.split(":")[0]}</a>
                  ))}
                </li>
              );
            })}
          </ol>
          {plan.target && (
            <p className="text-xs text-neutral-600 mt-3">
              <b>Registrar:</b> “{plan.target.quote}” <span className="text-neutral-400">({fileName(plan.target.source_file)}, {plan.target.loc})</span>
            </p>
          )}
          {plan.fallback && <p className="text-xs text-neutral-600 mt-1"><b>If the plan slips:</b> “{plan.fallback}”</p>}
        </Card>
      )}

      <section>
        <h2 className="font-medium mb-2">Drafts waiting for review</h2>
        <div className="grid md:grid-cols-2 gap-3">
          {drafts.map((d) => {
            const todos = d.sections.reduce((n, s) => n + s.blocks.filter((b) => b.kind === "todo").length, 0);
            const problems = d.sections.reduce((n, s) => n + s.blocks.filter((b) => b.kind === "warning").length, 0);
            return (
              <Link key={d.id} href={`/actions/${d.id}`} className="block">
                <Card className="p-4 h-full hover:border-neutral-400">
                  <div className="flex items-start gap-2">
                    <div className="font-medium flex-1 min-w-0">{d.title.replace(" (draft)", "")}</div>
                    <DraftStatus draft={d} />
                  </div>
                  <p className="text-sm text-neutral-600 mt-1">{d.purpose}</p>
                  <div className="text-xs text-neutral-500 mt-2">
                    {d.sections.length} sections · <span className="text-red-700">{problems} problem{problems === 1 ? "" : "s"} to fix first</span> · {todos} parts to complete · findings {d.related_findings.join(", ")}
                  </div>
                  <div className="text-sm text-neutral-700 mt-2">Open draft →</div>
                </Card>
              </Link>
            );
          })}
        </div>
      </section>

      <section className="space-y-2">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="font-medium">Workstreams, highest priority first</h2>
          <Legend items={[["red", "has major findings"], ["amber", "minor findings only"]]} />
        </div>
        {workstreams.map((w) => {
          const tone = w.severity.major ? TONE.red : w.severity.minor ? TONE.amber : TONE.grey;
          return (
            <Card key={w.id} className="p-4 scroll-mt-4" >
              <div id={w.id} className="flex gap-3 items-start">
                <span className="w-8 h-8 rounded-full text-sm font-semibold text-white flex items-center justify-center shrink-0" style={{ background: tone }}>{w.rank}</span>
                <div className="flex-1 min-w-0">
                  <h3 className="font-medium">{w.title}</h3>
                  {w.open_items.length > 0 && <div className="text-xs text-neutral-600 mt-0.5">Open: {w.open_items.join(", ")}</div>}
                  <dl className="grid grid-cols-[6.5rem_1fr] gap-x-3 gap-y-0.5 text-sm mt-2">
                    <dt className="text-neutral-500">When</dt>
                    <dd className="first-letter:uppercase">{w.when}{w.plan_step ? <span className="text-xs text-neutral-400"> · company plan step {w.plan_step}</span> : ""}</dd>
                    <dt className="text-neutral-500">Owner</dt>
                    <dd>{w.suggested_owner} <span className="text-xs text-neutral-400">(suggested)</span></dd>
                    <dt className="text-neutral-500">Clauses</dt>
                    <dd>{w.clauses.join(", ")}{w.missing_clauses.length > 0 && <span className="text-red-700"> · missing today: {w.missing_clauses.join(", ")}</span>}</dd>
                  </dl>
                </div>
                <div className="text-right shrink-0">
                  <div className="text-xl font-semibold tabular-nums leading-none">{w.score}</div>
                  <div className="text-[10px] text-neutral-500">priority</div>
                </div>
              </div>
              <details className="mt-3 group">
                <summary className="text-sm text-neutral-700 cursor-pointer select-none">
                  {w.items.length} finding{w.items.length === 1 ? "" : "s"}:{" "}
                  <span className="text-red-700">{w.severity.major ?? 0} major</span> · {w.severity.minor ?? 0} minor · {w.severity.observation ?? 0} obs.
                  {w.customer_findings.length > 0 && <span className="text-red-700"> · a customer is waiting</span>}
                </summary>
                <ul className="mt-2 divide-y divide-neutral-100">
                  {w.items.map((i) => (
                    <li key={i.id} className="py-2 flex flex-wrap sm:flex-nowrap gap-x-3 gap-y-1 items-start">
                      <SeverityBadge s={i.severity} />
                      <div className="flex-1 min-w-0">
                        <Link href={`/findings#${i.id}`} className="text-sm hover:underline">{i.id}: {i.title}</Link>
                        <div className="text-xs text-neutral-600 mt-0.5">Fix: {i.action}</div>
                      </div>
                    </li>
                  ))}
                </ul>
              </details>
            </Card>
          );
        })}
        <details className="bg-neutral-50 rounded-md p-3 text-xs text-neutral-700" open>
          <summary className="font-medium cursor-pointer">How priority is calculated</summary>
          <p className="mt-1">{method}</p>
          <p className="mt-1 text-neutral-500">Deterministic rule over the findings and the readiness map. No AI.</p>
        </details>
      </section>
    </div>
  );
}
