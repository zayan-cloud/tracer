// Equipment visuals: plain SVG/HTML (no chart library), server-renderable, scale to phone width.
import type { EqStatus, Instrument } from "@/lib/data";

export const EQ_COLOR: Record<EqStatus, string> = {
  overdue: "#dc2626",     // red-600
  due_soon: "#f59e0b",    // amber-500
  ok: "#059669",          // emerald-600
  never: "#9ca3af",       // gray-400
  not_required: "#e5e7eb",
};
export const EQ_LABEL: Record<EqStatus, string> = {
  overdue: "Overdue", due_soon: "Due within 30 days", ok: "OK", never: "Never calibrated", not_required: "No calibration required",
};
const ORDER: EqStatus[] = ["overdue", "due_soon", "ok", "never"];

/** Donut of the 4 statuses, counts written on each slice (or just outside it when the slice is thin). */
export function StatusDonut({ counts, size = 180, legend = true }: { counts: Record<EqStatus, number>; size?: number; legend?: boolean }) {
  const total = ORDER.reduce((a, k) => a + (counts[k] ?? 0), 0);
  const R = 62, W = 30, C = 2 * Math.PI * R;
  const keys = ORDER.filter((k) => counts[k] > 0);
  const fracs = keys.map((k) => counts[k] / total);
  const starts = fracs.map((_, n) => fracs.slice(0, n).reduce((a, b) => a + b, 0));
  const slices = keys.map((k, n) => {
    const frac = fracs[n];
    const start = starts[n];
    const mid = (start + frac / 2) * 2 * Math.PI - Math.PI / 2;
    const thin = frac < 0.09;
    const lr = thin ? R + W / 2 + 12 : R;
    return { k, frac, start, x: 100 + lr * Math.cos(mid), y: 100 + lr * Math.sin(mid), thin };
  });
  return (
    <div className={`flex ${legend ? "flex-col sm:flex-row" : ""} items-center gap-4`}>
      <svg viewBox="-6 -6 212 212" width={size} height={size} role="img" className="shrink-0"
           aria-label={`Instruments by status: ${slices.map((s) => `${counts[s.k]} ${EQ_LABEL[s.k]}`).join(", ")}`}>
        {slices.map((s) => (
          <circle key={s.k} cx="100" cy="100" r={R} fill="none" stroke={EQ_COLOR[s.k]} strokeWidth={W}
                  strokeDasharray={`${Math.max(0, s.frac * C - 2)} ${C}`} strokeDashoffset={-s.start * C}
                  transform="rotate(-90 100 100)" />
        ))}
        {slices.map((s) => (
          <text key={`t-${s.k}`} x={s.x} y={s.y} textAnchor="middle" dominantBaseline="central"
                className="font-semibold" fontSize="17" fill={s.thin ? "#171717" : "#fff"}>{counts[s.k]}</text>
        ))}
        <text x="100" y={size >= 140 ? 94 : 100} textAnchor="middle" dominantBaseline="central" fontSize={size >= 140 ? 30 : 38} className="font-semibold" fill="#171717">{total}</text>
        {size >= 140 && <text x="100" y="120" textAnchor="middle" fontSize="12" fill="#737373">instruments</text>}
      </svg>
      {legend && (
        <ul className="text-sm space-y-1.5">
          {ORDER.map((k) => (
            <li key={k} className="flex items-center gap-2">
              <span className="w-3 h-3 rounded-sm shrink-0" style={{ background: EQ_COLOR[k] }} />
              <span className="tabular-nums font-semibold w-5 text-right">{counts[k] ?? 0}</span>
              <span className="text-neutral-700">{EQ_LABEL[k]}</span>
            </li>
          ))}
          {counts.not_required > 0 && (
            <li className="text-xs text-neutral-500 pt-1">+{counts.not_required} gauge with no calibration required (not charted)</li>
          )}
        </ul>
      )}
    </div>
  );
}

const day = (s: string) => new Date(s + "T00:00:00Z").getTime();

/** Sort key for the timeline: most overdue first (never-calibrated counted from when it went into use). */
export function overdueDays(i: Instrument, asOf: string): number {
  if (i.status === "overdue") return i.days_overdue ?? 0;
  if (i.status === "never") return i.in_use_since ? Math.round((day(asOf) - day(i.in_use_since)) / 864e5) : 10000;
  if (i.status === "not_required") return -1e6;
  return -(i.days_to_due ?? 0);
}

export function timelineDomain(items: Instrument[], asOf: string) {
  const ds = items.flatMap((i) => [i.last_cal, i.due, i.in_use_since]).filter((d): d is string => !!d && /^\d{4}-\d{2}-\d{2}$/.test(d));
  const lo = Math.min(...ds.map(day));
  const hi = Math.max(...ds.map(day), day(asOf));
  const pad = (hi - lo) * 0.03;
  return { lo: lo - pad, hi: hi + pad };
}

export function ticks(lo: number, hi: number): { t: number; label: string; short: string }[] {
  const out = [];
  const d = new Date(lo);
  d.setUTCDate(1);
  d.setUTCMonth(Math.ceil((d.getUTCMonth() + 1) / 6) * 6);  // next Jan or Jul
  while (d.getTime() < hi) {
    const m = d.toLocaleString("en", { month: "short", timeZone: "UTC" });
    out.push({ t: d.getTime(), label: `${m} ${d.getUTCFullYear()}`, short: `${m} '${String(d.getUTCFullYear()).slice(2)}` });
    d.setUTCMonth(d.getUTCMonth() + 6);
  }
  return out;
}

/** One row's bar: last cal -> due (grey if overdue, green/amber otherwise), red from due -> today when overdue.
 *  Gridlines and the today line extend into the row padding so they read as one continuous line down the chart. */
export function TimelineBar({ i, lo, hi, asOf, grid = [] }: { i: Instrument; lo: number; hi: number; asOf: string; grid?: number[] }) {
  const pct = (t: number) => `${(100 * (t - lo)) / (hi - lo)}%`;
  const width = (a: number, b: number) => `${(100 * Math.max(0, b - a)) / (hi - lo)}%`;
  const today = day(asOf);
  const last = i.last_cal && /^\d{4}-/.test(i.last_cal) ? day(i.last_cal) : null;
  const due = i.due ? day(i.due) : null;
  const bar = "absolute top-1/2 -translate-y-1/2 h-3";
  return (
    <div className="relative h-5">
      {grid.map((t) => <div key={t} className="absolute -top-2 -bottom-2 sm:-top-5 sm:-bottom-5 w-px bg-neutral-200" style={{ left: pct(t) }} />)}
      {i.status === "never" && (
        <div className={`${bar} rounded border border-dashed border-gray-500 bg-gray-200`}
             style={{ left: pct(i.in_use_since ? day(i.in_use_since) : lo), width: width(i.in_use_since ? day(i.in_use_since) : lo, today) }}
             title={`In use since ${i.in_use_since ?? "?"}, never calibrated`} />
      )}
      {last !== null && due !== null && (
        <div className={`${bar} ${i.status === "overdue" ? "rounded-l" : "rounded"}`}
             style={{ left: pct(last), width: width(last, due), background: i.status === "overdue" ? "#d4d4d4" : EQ_COLOR[i.status] }}
             title={`Calibrated ${i.last_cal}, due ${i.due}`} />
      )}
      {i.status === "overdue" && due !== null && (
        <div className={`${bar} rounded-r`} style={{ left: pct(due), width: width(due, today), background: EQ_COLOR.overdue }}
             title={`${i.days_overdue} days overdue`} />
      )}
      {due !== null && <div className="absolute top-0 bottom-0 w-0.5 bg-neutral-600" style={{ left: pct(due) }} title={`Due ${i.due}`} />}
      <div className="absolute -top-2 -bottom-2 sm:-top-5 sm:-bottom-5 w-0.5 bg-neutral-900 z-10" style={{ left: pct(today) }} />
    </div>
  );
}
