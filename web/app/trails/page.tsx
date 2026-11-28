import Link from "next/link";
import { blasts, trails } from "@/lib/data";
import { Card, Legend } from "@/components/ui";
import BlastList from "@/components/BlastList";

export default function TrailsIndex() {
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Trails and blast radius</h1>
        <p className="text-sm text-neutral-600 mt-1 max-w-3xl">
          A trail follows a customer complaint through every record an auditor would pull. Blast radius goes the other
          way: from a bad instrument or process to every part, job and customer it touched.
        </p>
      </div>
      <Legend items={[["red", "record missing or contradicts"], ["amber", "partial or unclear"], ["green", "record checks out"]]} />
      <div className="grid md:grid-cols-2 gap-3">
        {trails.map((t) => (
          <Link key={t.id} href={`/trails/${t.id}`}>
            <Card className="p-4 hover:border-neutral-400">
              <div className="font-medium">{t.id.replace("TRAIL-", "Complaint ")}</div>
              <div className="text-xs text-neutral-500">job {t.job ?? "not identified"} · part {t.part ?? "–"} · {t.hops.length} steps</div>
              <div className="flex gap-1 mt-3">
                {t.hops.map((h, i) => (
                  <span key={i} className={`h-2 flex-1 rounded ${h.status === "red" ? "bg-red-600" : h.status === "amber" ? "bg-amber-500" : "bg-emerald-600"}`} />
                ))}
                {t.hops.length === 0 && <span className="text-xs text-neutral-400">No linked records found</span>}
              </div>
            </Card>
          </Link>
        ))}
      </div>
      <h2 className="font-medium pt-2">Blast radius</h2>
      <BlastList items={blasts} />
    </div>
  );
}
