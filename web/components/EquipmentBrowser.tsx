"use client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import type { Instrument } from "@/lib/data";
import { Card, SeverityBadge } from "@/components/ui";
import { EQ_COLOR, EQ_LABEL, TimelineBar, overdueDays, ticks, timelineDomain } from "@/components/Equipment";

function StatusPill({ i }: { i: Instrument }) {
  const text = i.status === "overdue" ? `${i.days_overdue} d overdue` : i.status === "due_soon" ? `due in ${i.days_to_due} d`
    : i.status === "ok" ? "OK" : i.status === "never" ? "never calibrated" : "no cal required";
  const dark = i.status === "never" || i.status === "not_required";
  return (
    <span className="text-[11px] px-2 py-0.5 rounded font-medium whitespace-nowrap"
          style={{ background: EQ_COLOR[i.status], color: dark ? "#262626" : "#fff" }}>{text}</span>
  );
}

function Detail({ i }: { i: Instrument }) {
  const rows: [string, string][] = [
    ["Status", EQ_LABEL[i.status] + (i.status === "overdue" ? ` (${i.days_overdue} days)` : i.status === "due_soon" ? ` (${i.days_to_due} days)` : "")],
    ["Last calibrated", i.last_cal ?? "–"],
    ["Due", i.due ?? "–"],
    ["Used for", i.used_for || "–"],
    ["Register says", i.register_status || "–"],
    ["Certificate (register says)", i.certificate ?? "none listed"],
  ];
  if (i.in_use_since) rows.splice(3, 0, ["In use since", i.in_use_since]);
  if (i.notes) rows.push(["Notes", i.notes]);
  return (
    <div className="space-y-4">
      <div>
        <div className="text-xs text-neutral-500">{i.rank ? `Priority #${i.rank} · score ${i.score}` : "Not ranked"}</div>
        <h2 className="font-semibold text-lg">{i.id}</h2>
        <div className="text-sm text-neutral-600">{i.name}</div>
      </div>
      <dl className="grid grid-cols-[8.5rem_1fr] gap-x-3 gap-y-1 text-sm">
        {rows.map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-neutral-500">{k}</dt>
            <dd className={`break-words ${k === "Status" && i.status === "overdue" ? "text-red-700 font-semibold" : ""}`}>{v}</dd>
          </div>
        ))}
      </dl>
      <div>
        <div className="text-[11px] uppercase tracking-wide text-neutral-500 mb-1">Linked findings ({i.findings.length})</div>
        {i.findings.length ? (
          <ul className="space-y-1.5">
            {i.findings.map((f) => (
              <li key={f.id} className="flex gap-2 items-start text-sm">
                <SeverityBadge s={f.severity} />
                <Link href={`/findings#${f.id}`} className="hover:underline min-w-0">{f.id}: {f.title}</Link>
              </li>
            ))}
          </ul>
        ) : <div className="text-xs text-neutral-400">None</div>}
      </div>
      <div>
        <div className="text-[11px] uppercase tracking-wide text-neutral-500 mb-1">Where it was used ({i.uses.length})</div>
        {i.uses.length ? (
          <ul className="space-y-1 text-xs">
            {i.uses.map((u, n) => (
              <li key={n} className="border-l-2 border-neutral-200 pl-2">
                <span className="font-medium break-all">{u.file.split("/").pop()}</span>
                <span className="text-neutral-500"> · {u.date || "undated"}{u.accept ? " · accepts product" : ""}</span>
                <div className="quote text-neutral-700 break-words">“{u.quote}”</div>
              </li>
            ))}
          </ul>
        ) : <div className="text-xs text-neutral-400">No use found in records</div>}
      </div>
      <div>
        <div className="text-[11px] uppercase tracking-wide text-neutral-500 mb-1">Affected jobs in the bad window ({i.jobs.length})</div>
        {i.jobs.length ? (
          <div className="overflow-x-auto">
            <table className="w-full text-xs min-w-[18rem]">
              <thead className="text-left text-neutral-500"><tr><th className="py-1">Date</th><th>Job</th><th>Part</th><th>NCR</th></tr></thead>
              <tbody>
                {i.jobs.map((j, n) => (
                  <tr key={n} className="border-t border-neutral-100"><td className="py-1 tabular-nums">{j.date}</td><td>{j.job ?? "–"}</td><td>{j.part}</td><td>{j.ncr ?? "–"}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <div className="text-xs text-neutral-400">None found in dated records</div>}
        {i.customers.length > 0 && <div className="text-xs text-neutral-600 mt-1">Customers: {i.customers.join(", ")}</div>}
      </div>
      <div className="text-xs text-neutral-500 border-t border-neutral-100 pt-2">
        Source: {i.source.source_file.split("/").pop()} · {i.source.loc}
      </div>
    </div>
  );
}

export default function EquipmentBrowser({ instruments, asOf, method }: { instruments: Instrument[]; asOf: string; method: string }) {
  const ranked = instruments.filter((i) => i.rank !== null).sort((a, b) => (a.rank ?? 99) - (b.rank ?? 99));
  const [sel, setSel] = useState<string>(ranked[0]?.id ?? instruments[0]?.id);
  const panel = useRef<HTMLDivElement>(null);
  const timeline = [...instruments].sort((a, b) => overdueDays(b, asOf) - overdueDays(a, asOf));
  const { lo, hi } = timelineDomain(instruments, asOf);
  const pct = (t: number) => `${(100 * (t - lo)) / (hi - lo)}%`;
  const todayT = new Date(asOf + "T00:00:00Z").getTime();
  // drop axis ticks that would collide with the "today" label
  const tk = ticks(lo, hi).filter((t) => Math.abs(t.t - todayT) / (hi - lo) > 0.11);

  useEffect(() => {
    const fromHash = () => {
      const h = decodeURIComponent(window.location.hash.slice(1));
      if (instruments.some((i) => i.id === h)) setSel(h);
    };
    fromHash();
    window.addEventListener("hashchange", fromHash);
    return () => window.removeEventListener("hashchange", fromHash);
  }, [instruments]);

  const choose = (id: string) => {
    setSel(id);
    history.replaceState(null, "", `#${id}`);
    if (window.innerWidth < 1024) setTimeout(() => panel.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 0);
  };
  const current = instruments.find((i) => i.id === sel)!;

  return (
    <div className="space-y-4">
      <Card className="p-4">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="font-medium">Calibration timeline</h2>
          <span className="text-xs text-neutral-500">Most overdue first · click a row for details</span>
        </div>
        <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-neutral-600 mt-2" aria-label="Colour key">
          <li className="flex items-center gap-1.5"><span className="w-4 h-2.5 rounded-sm" style={{ background: EQ_COLOR.overdue }} /> overdue (due date → today)</li>
          <li className="flex items-center gap-1.5"><span className="w-4 h-2.5 rounded-sm" style={{ background: EQ_COLOR.due_soon }} /> due within 30 days</li>
          <li className="flex items-center gap-1.5"><span className="w-4 h-2.5 rounded-sm" style={{ background: EQ_COLOR.ok }} /> OK</li>
          <li className="flex items-center gap-1.5"><span className="w-4 h-2.5 rounded-sm border border-dashed border-gray-500 bg-gray-200" /> never calibrated</li>
          <li className="flex items-center gap-1.5"><span className="w-4 h-2.5 rounded-sm bg-neutral-300" /> calibrated period</li>
          <li className="flex items-center gap-1.5"><span className="w-0.5 h-3 bg-neutral-600" /> due date</li>
        </ul>
        <div className="mt-3">
          <div className="grid sm:grid-cols-[15rem_1fr] gap-x-3 px-1 border-b border-neutral-200 pb-1">
            <div className="hidden sm:block text-[11px] uppercase tracking-wide text-neutral-500 self-end">Instrument</div>
            <div className="relative h-6 text-[11px] text-neutral-500">
              {tk.map((t) => (
                <span key={t.t} style={{ left: pct(t.t) }}
                      className={`absolute bottom-0 -translate-x-1/2 whitespace-nowrap tabular-nums ${Math.abs(t.t - todayT) / (hi - lo) < 0.22 ? "hidden md:block" : ""}`}>
                  <span className="hidden md:inline">{t.label}</span><span className="md:hidden">{t.short}</span>
                </span>
              ))}
              <span className="absolute bottom-0 -translate-x-1/2 whitespace-nowrap rounded bg-neutral-900 text-white font-semibold px-1.5 py-px"
                    style={{ left: pct(todayT) }}>today</span>
            </div>
          </div>
          <ul>
            {timeline.map((i) => (
              <li key={i.id} className="border-b border-neutral-100 last:border-0">
                <button onClick={() => choose(i.id)}
                        className={`w-full text-left grid sm:grid-cols-[15rem_1fr] gap-x-3 gap-y-1.5 items-center py-2 px-1 border-l-[3px] ${i.status === "overdue" ? "border-l-red-600" : "border-l-transparent"} ${sel === i.id ? "bg-neutral-100" : "hover:bg-neutral-50"}`}>
                  <span className="min-w-0 pl-1">
                    <span className="flex items-center justify-between gap-2">
                      <span className="text-sm font-medium tabular-nums">{i.id}</span>
                      <StatusPill i={i} />
                    </span>
                    <span className="block text-xs text-neutral-500 leading-snug break-words mt-0.5">{i.name}</span>
                  </span>
                  {i.status === "not_required"
                    ? <span className="text-xs text-neutral-400">No calibration required per register</span>
                    : <TimelineBar i={i} lo={lo} hi={hi} asOf={asOf} grid={tk.map((t) => t.t)} />}
                </button>
              </li>
            ))}
          </ul>
        </div>
      </Card>

      <div className="grid lg:grid-cols-[1fr_24rem] gap-4 items-start">
        <Card className="p-4 min-w-0">
          <h2 className="font-medium">Fix first: priority ranking</h2>
          <ol className="mt-3 space-y-2">
            {ranked.map((i) => (
              <li key={i.id}>
                <button onClick={() => choose(i.id)}
                        className={`w-full text-left flex gap-3 items-start p-2 rounded border ${sel === i.id ? "border-neutral-800 bg-neutral-50" : "border-neutral-200 hover:border-neutral-400"}`}>
                  <span className="w-7 h-7 rounded-full text-sm font-semibold flex items-center justify-center shrink-0 text-white"
                        style={{ background: i.score > 0 ? EQ_COLOR[i.status] : "#a3a3a3" }}>{i.rank}</span>
                  <span className="flex-1 min-w-0">
                    <span className="flex flex-wrap items-baseline gap-x-2">
                      <span className="font-medium text-sm">{i.id}</span>
                      <span className="text-xs text-neutral-500 break-words">{i.name}</span>
                    </span>
                    <span className="block text-xs text-neutral-700 mt-0.5">{i.why}</span>
                  </span>
                  <span className="text-right shrink-0">
                    <span className="block text-lg font-semibold tabular-nums leading-none">{i.score}</span>
                    <span className="text-[10px] text-neutral-500">score</span>
                  </span>
                </button>
              </li>
            ))}
          </ol>
          <details className="mt-4 bg-neutral-50 rounded-md p-3 text-xs text-neutral-700" open>
            <summary className="font-medium cursor-pointer">How priority is calculated</summary>
            <p className="mt-1">{method}</p>
            <p className="mt-1 text-neutral-500">Deterministic rule over the calibration register, findings and blast radius. No AI.</p>
          </details>
        </Card>
        <div ref={panel} className="scroll-mt-4 lg:sticky lg:top-4 min-w-0">
          <Card className="p-4">{current && <Detail i={current} />}</Card>
        </div>
      </div>
    </div>
  );
}
