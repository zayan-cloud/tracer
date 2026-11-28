import type { Blast } from "@/lib/data";
import { Card, EvidenceList } from "@/components/ui";

export default function BlastList({ items }: { items: Blast[] }) {
  return (
    <div className="space-y-3">
      {items.map((b) => (
        <Card key={b.id} className="p-4">
          <div className="flex flex-wrap items-baseline gap-2">
            <h3 className="font-medium">{b.source}</h3>
            <span className="text-xs text-neutral-500 tabular-nums">window {b.window.from} → {b.window.to}</span>
          </div>
          <div className="grid md:grid-cols-3 gap-3 mt-3 text-sm">
            <div>
              <div className="text-[11px] uppercase tracking-wide text-neutral-500">Parts</div>
              <div className="mt-1">{b.parts.length ? b.parts.join(", ") : <span className="text-neutral-400">none routed</span>}</div>
            </div>
            <div>
              <div className="text-[11px] uppercase tracking-wide text-neutral-500">Jobs / NCRs in window</div>
              <div className="mt-1 tabular-nums">{b.jobs.length}</div>
            </div>
            <div>
              <div className="text-[11px] uppercase tracking-wide text-neutral-500">Customers</div>
              <div className="mt-1">{b.customers.length ? b.customers.map((c) => c.customer).join(", ") : <span className="text-neutral-400">not found</span>}</div>
            </div>
          </div>
          {b.jobs.length > 0 && (
            <div className="overflow-x-auto mt-3"><table className="w-full text-xs min-w-[30rem]">
              <thead className="text-neutral-500 text-left"><tr><th className="py-1">Date</th><th>Job</th><th>Part</th><th>NCR</th><th>Source</th></tr></thead>
              <tbody>
                {b.jobs.map((j, i) => (
                  <tr key={i} className="border-t border-neutral-100">
                    <td className="py-1 tabular-nums">{j.date}</td><td>{j.job ?? "–"}</td><td>{j.part}</td><td>{j.ncr ?? "–"}</td>
                    <td className="text-neutral-500">{j.evidence.source_file.split("/").pop()}</td>
                  </tr>
                ))}
              </tbody>
            </table></div>
          )}
          <details className="mt-3">
            <summary className="text-xs text-neutral-600 cursor-pointer">Why this window, routing and direct use ({b.why.length + b.routing.length + b.direct_use.length} quotes)</summary>
            <div className="mt-2 space-y-3">
              <EvidenceList items={b.why} />
              <EvidenceList items={b.routing} empty="" />
              <EvidenceList items={b.direct_use} empty="" />
            </div>
          </details>
          <p className="text-xs text-neutral-500 mt-2">{b.note}</p>
        </Card>
      ))}
    </div>
  );
}
