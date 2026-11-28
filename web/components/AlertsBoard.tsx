"use client";
// Pick any "as of" date: see what is already red and what turns red in the next 30 / 60 / 90 days.
import { useMemo, useState } from "react";
import type { AlertItem } from "@/lib/data";
import { fileName } from "@/lib/data";
import { Card } from "@/components/ui";

const DAY = 864e5;
const t = (s: string) => new Date(s + "T00:00:00Z").getTime();
const iso = (ms: number) => new Date(ms).toISOString().slice(0, 10);
const nice = (s: string) => new Date(s + "T00:00:00Z").toLocaleDateString("en", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });

const plural = (n: number, w: string) => `${n} ${w}${n === 1 ? "" : "s"}`;

type Bucket = "red" | "d30" | "d60" | "d90";
const BUCKETS: { key: Bucket; title: string; sub: string; dot: string; head: string }[] = [
  { key: "red", title: "Red now", sub: "past due or expired", dot: "#dc2626", head: "text-red-700" },
  { key: "d30", title: "Turns red within 30 days", sub: "act now", dot: "#f59e0b", head: "text-amber-700" },
  { key: "d60", title: "In 31–60 days", sub: "plan it", dot: "#fcd34d", head: "text-amber-700" },
  { key: "d90", title: "In 61–90 days", sub: "on the horizon", dot: "#fef3c7", head: "text-neutral-700" },
];

function bucketOf(i: AlertItem, at: number): Bucket | "later" | "not_yet" {
  if (i.start && t(i.start) > at) return "not_yet";
  const d = (t(i.red_on) - at) / DAY;  // red from the day after red_on
  if (d < 0) return "red";
  if (d < 30) return "d30";
  if (d < 60) return "d60";
  if (d < 90) return "d90";
  return "later";
}

export default function AlertsBoard({ items, asOf, kinds, presets }: {
  items: AlertItem[]; asOf: string; kinds: Record<string, string>; presets: { label: string; date: string }[];
}) {
  const [date, setDate] = useState(asOf);
  const [kind, setKind] = useState<string>("all");
  const at = t(date || asOf);
  const groups = useMemo(() => {
    const g: Record<string, AlertItem[]> = { red: [], d30: [], d60: [], d90: [], later: [] };
    for (const i of items) {
      if (kind !== "all" && i.kind !== kind) continue;
      const b = bucketOf(i, at);
      if (b !== "not_yet") g[b].push(i);
    }
    return g;
  }, [items, kind, at]);
  const newlyRed = items.filter((i) => (kind === "all" || i.kind === kind) && bucketOf(i, at) === "red" && bucketOf(i, t(asOf)) !== "red").length;

  return (
    <div className="space-y-4">
      <Card className="p-4">
        <div className="flex flex-wrap items-end gap-x-6 gap-y-3">
          <label className="text-sm">
            <span className="block text-xs text-neutral-500 mb-1">Show the picture as of</span>
            <input type="date" value={date} min="2025-01-01" max="2028-12-31" onChange={(e) => setDate(e.target.value || asOf)}
                   className="border border-neutral-300 rounded-md px-2 py-1.5 text-sm tabular-nums focus:outline-none focus:ring-2 focus:ring-neutral-400" />
          </label>
          <div className="flex flex-wrap gap-1.5">
            {presets.map((p) => (
              <button key={p.label} onClick={() => setDate(p.date)}
                      className={`text-xs px-2.5 py-1.5 rounded-md border ${date === p.date ? "bg-neutral-900 text-white border-neutral-900" : "border-neutral-300 hover:bg-neutral-50"}`}>
                {p.label}
              </button>
            ))}
          </div>
          <label className="text-sm sm:ml-auto">
            <span className="block text-xs text-neutral-500 mb-1">Type</span>
            <select value={kind} onChange={(e) => setKind(e.target.value)} className="border border-neutral-300 rounded-md px-2 py-1.5 text-sm">
              <option value="all">All types</option>
              {Object.entries(kinds).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
            </select>
          </label>
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mt-4">
          {BUCKETS.map((b) => (
            <a key={b.key} href={`#${b.key}`} className="rounded-lg border border-neutral-200 p-3 hover:border-neutral-400">
              <div className="flex items-center gap-1.5 text-xs text-neutral-600">
                <span className="w-2.5 h-2.5 rounded-sm border border-black/10" style={{ background: b.dot }} />{b.title}
              </div>
              <div className={`text-2xl font-semibold tabular-nums mt-1 ${b.head}`}>{groups[b.key].length}</div>
            </a>
          ))}
        </div>
        {date !== asOf && (
          <p className="text-xs text-neutral-600 mt-3">
            On {nice(date)}{t(date) > t(asOf) ? `, if nothing is fixed, ${newlyRed} more item${newlyRed === 1 ? "" : "s"} will be red than on the snapshot date (${nice(asOf)}).` : ` (before the snapshot date ${nice(asOf)}).`}
          </p>
        )}
      </Card>

      <div className="grid md:grid-cols-2 xl:grid-cols-4 gap-4 items-start">
        {BUCKETS.map((b) => (
          <section key={b.key} id={b.key} className="min-w-0 scroll-mt-4">
            <h2 className={`font-medium text-sm flex items-center gap-1.5 ${b.head}`}>
              <span className="w-2.5 h-2.5 rounded-sm border border-black/10" style={{ background: b.dot }} />{b.title}
              <span className="text-neutral-400 font-normal">({groups[b.key].length})</span>
            </h2>
            <ul className="mt-2 space-y-2">
              {groups[b.key].length === 0 && <li className="text-xs text-neutral-400 border border-dashed border-neutral-200 rounded-lg p-3">Nothing here.</li>}
              {groups[b.key].map((i) => {
                const days = Math.round((t(i.red_on) - at) / DAY);
                return (
                  <li key={i.id} className={`bg-white border rounded-lg p-3 ${b.key === "red" ? "border-red-200 border-l-[3px] border-l-red-600" : "border-neutral-200"}`}>
                    <div className="text-[11px] uppercase tracking-wide text-neutral-500">{kinds[i.kind]}</div>
                    <div className="text-sm font-medium break-words">{i.subject}</div>
                    <div className="text-xs text-neutral-600 mt-0.5">{i.detail}</div>
                    <div className={`text-xs mt-1 font-medium ${b.key === "red" ? "text-red-700" : "text-amber-700"}`}>
                      {b.key === "red" ? `Red since ${nice(iso(t(i.red_on) + DAY))} (${plural(-days, "day")})` : `Turns red ${nice(iso(t(i.red_on) + DAY))} (in ${plural(days + 1, "day")})`}
                    </div>
                    <details className="mt-1.5">
                      <summary className="text-[11px] text-neutral-500 cursor-pointer select-none">Source</summary>
                      <div className="text-[11px] text-neutral-500 mt-1 break-all">{fileName(i.source.source_file)} · {i.source.loc}</div>
                      <div className="quote text-xs text-neutral-700 break-words">“{i.source.quote}”</div>
                    </details>
                  </li>
                );
              })}
            </ul>
          </section>
        ))}
      </div>
      {groups.later.length > 0 && (
        <p className="text-xs text-neutral-500">{groups.later.length} more item{groups.later.length === 1 ? "" : "s"} turn red more than 90 days after this date.</p>
      )}
    </div>
  );
}
