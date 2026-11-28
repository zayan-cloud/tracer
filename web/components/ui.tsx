import type { Evidence } from "@/lib/data";
import { fileName } from "@/lib/data";

export const SEV_STYLE: Record<string, string> = {
  major: "bg-red-50 text-red-800 border-red-200",
  minor: "bg-amber-50 text-amber-800 border-amber-200",
  observation: "bg-slate-50 text-slate-700 border-slate-200",
};

export const STATUS_STYLE: Record<string, string> = {
  red: "bg-red-600",
  amber: "bg-amber-500",
  green: "bg-emerald-600",
  Met: "bg-emerald-600 text-white",
  Partly: "bg-amber-500 text-amber-950",
  Missing: "bg-red-600 text-white",
};

/** One meaning per colour, everywhere: red = problem, amber = partial / due soon, green = OK, grey = no data / not checked. */
export const TONE = { red: "#dc2626", amber: "#f59e0b", green: "#059669", grey: "#9ca3af" } as const;
export type Tone = keyof typeof TONE;

export function Legend({ items, className = "" }: { items: [Tone, string][]; className?: string }) {
  return (
    <ul className={`flex flex-wrap gap-x-4 gap-y-1 text-xs text-neutral-600 ${className}`} aria-label="Colour key">
      {items.map(([t, label]) => (
        <li key={label} className="flex items-center gap-1.5">
          <span className="w-2.5 h-2.5 rounded-sm shrink-0" style={{ background: TONE[t] }} />{label}
        </li>
      ))}
    </ul>
  );
}

export function SeverityBadge({ s }: { s: string }) {
  return <span className={`text-[11px] uppercase tracking-wide font-medium px-2 py-0.5 rounded border shrink-0 ${SEV_STYLE[s] ?? ""}`}>{s}</span>;
}

export function Card({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  return <div className={`bg-white border border-neutral-200 rounded-lg ${className}`}>{children}</div>;
}

export function Stat({ label, value, sub }: { label: string; value: React.ReactNode; sub?: React.ReactNode }) {
  return (
    <Card className="p-4">
      <div className="text-xs text-neutral-500">{label}</div>
      <div className="text-2xl font-semibold mt-1 tabular-nums">{value}</div>
      {sub && <div className="text-xs text-neutral-500 mt-1">{sub}</div>}
    </Card>
  );
}

/** "ID: AV-CAL-006 | Due: 2026-02-28 | Status: OVERDUE" -> [["ID","AV-CAL-006"], ...] when it looks like a register row. */
export function labelPairs(quote: string): [string, string][] | null {
  const parts = quote.replace(/…$/, "").split(" | ");
  if (parts.length < 2) return null;
  const pairs = parts.map((p) => {
    const m = p.match(/^([^:|]{1,40}):\s*(.*)$/);
    return m ? ([m[1].trim(), m[2].trim()] as [string, string]) : null;
  });
  const ok = pairs.filter(Boolean) as [string, string][];
  return ok.length >= 2 && ok.length >= parts.length - 1 ? ok : null;
}

export function EvidenceItem({ e }: { e: Evidence }) {
  const pairs = labelPairs(e.quote);
  return (
    <li className="border-l-2 border-neutral-200 pl-3 py-1 min-w-0">
      <div className="text-xs text-neutral-500 flex flex-wrap gap-x-2">
        <span className="font-medium text-neutral-800 break-all">{fileName(e.source_file)}</span>
        <span>· {e.loc}</span>
        {e.role && <span className="text-neutral-400">· {e.role}</span>}
        {typeof e.confidence === "number" && e.confidence < 0.8 && <span className="text-amber-700">· low confidence {e.confidence}</span>}
      </div>
      {pairs ? (
        <dl className="mt-1 grid grid-cols-[minmax(5rem,auto)_1fr] gap-x-3 gap-y-0.5 text-xs">
          {pairs.map(([k, v], i) => (
            <div key={i} className="contents">
              <dt className="text-neutral-500 truncate">{k}</dt>
              <dd className={`text-neutral-900 break-words ${/overdue|expired|never|lapsed|open|pending/i.test(v) ? "font-semibold text-red-700" : ""}`}>{v || "–"}</dd>
            </div>
          ))}
        </dl>
      ) : (
        <div className="quote text-neutral-800 mt-0.5 whitespace-pre-wrap break-words">“{e.quote}”</div>
      )}
      {e.translation && <div className="text-xs text-neutral-500 mt-0.5">EN (glossary, partial): {e.translation}</div>}
    </li>
  );
}

/** First `limit` items visible; the rest behind a native "+N more" disclosure (works without JavaScript). */
export function EvidenceList({ items, empty = "None", limit = 2 }: { items: Evidence[]; empty?: string; limit?: number }) {
  if (!items?.length) return empty ? <div className="text-xs text-neutral-400">{empty}</div> : null;
  const head = items.slice(0, limit);
  const rest = items.slice(limit);
  return (
    <div>
      <ul className="space-y-2">{head.map((e, i) => <EvidenceItem key={i} e={e} />)}</ul>
      {rest.length > 0 && (
        <details className="mt-2 group">
          <summary className="text-xs text-neutral-600 cursor-pointer select-none hover:text-neutral-900 list-none">
            <span className="group-open:hidden">+{rest.length} more</span>
            <span className="hidden group-open:inline">Show fewer</span>
          </summary>
          <ul className="space-y-2 mt-2">{rest.map((e, i) => <EvidenceItem key={i} e={e} />)}</ul>
        </details>
      )}
    </div>
  );
}
