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
  Partly: "bg-amber-400 text-amber-950",
  Missing: "bg-red-600 text-white",
};

export function SeverityBadge({ s }: { s: string }) {
  return <span className={`text-[11px] uppercase tracking-wide font-medium px-2 py-0.5 rounded border ${SEV_STYLE[s] ?? ""}`}>{s}</span>;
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

export function EvidenceItem({ e }: { e: Evidence }) {
  return (
    <li className="border-l-2 border-neutral-200 pl-3 py-1">
      <div className="text-xs text-neutral-500 flex flex-wrap gap-x-2">
        <span className="font-medium text-neutral-800 break-all">{fileName(e.source_file)}</span>
        <span>· {e.loc}</span>
        {e.role && <span className="text-neutral-400">· {e.role}</span>}
        {typeof e.confidence === "number" && e.confidence < 0.8 && <span className="text-amber-700">· low confidence {e.confidence}</span>}
      </div>
      <div className="quote text-neutral-800 mt-0.5 whitespace-pre-wrap break-words">“{e.quote}”</div>
      {e.translation && <div className="text-xs text-neutral-500 mt-0.5">EN (glossary, partial): {e.translation}</div>}
    </li>
  );
}

export function EvidenceList({ items, empty = "None" }: { items: Evidence[]; empty?: string }) {
  if (!items?.length) return <div className="text-xs text-neutral-400">{empty}</div>;
  return <ul className="space-y-2">{items.map((e, i) => <EvidenceItem key={i} e={e} />)}</ul>;
}
