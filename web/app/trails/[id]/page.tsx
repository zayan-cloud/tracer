import Link from "next/link";
import { Suspense } from "react";
import { notFound } from "next/navigation";
import { blasts, trails } from "@/lib/data";
import TrailChain from "@/components/TrailChain";
import BlastList from "@/components/BlastList";

export async function generateStaticParams() {
  return trails.map((t) => ({ id: t.id }));
}

// The URL param is read inside <Suspense> so navigation stays instant (Next.js 16 guidance).
export default function TrailPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense fallback={<p className="text-sm text-neutral-500">Loading trail…</p>}>
      <TrailContent params={params} />
    </Suspense>
  );
}

async function TrailContent({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const t = trails.find((x) => x.id === id);
  if (!t) notFound();
  // blast radius relevant to this trail: instruments / equipment named in its hops
  const text = JSON.stringify(t.hops);
  const related = blasts.filter((b) => text.includes(b.id.replace("BLAST-", "").replace("-condition", "")) || b.id.endsWith("-condition"));
  return (
    <div className="space-y-5">
      <div>
        <Link href="/trails" className="text-sm text-neutral-500 hover:underline">← Trails</Link>
        <h1 className="text-xl font-semibold tracking-tight mt-1">{t.id.replace("TRAIL-", "Complaint ")}: job {t.job ?? "?"}, part {t.part ?? "?"}</h1>
        <p className="text-sm text-neutral-600">Click a step to see its source quotes. Red = contradicted or missing record, amber = gap or inconsistency, green = consistent.</p>
      </div>
      {t.hops.length ? <TrailChain hops={t.hops} /> : <p className="text-sm text-neutral-500">No linked records were found for this complaint.</p>}
      {related.length > 0 && (
        <section className="space-y-2">
          <h2 className="font-medium">Blast radius from what this trail found</h2>
          <BlastList items={related} />
        </section>
      )}
    </div>
  );
}
