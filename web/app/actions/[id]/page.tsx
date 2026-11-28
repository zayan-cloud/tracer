import Link from "next/link";
import { Suspense } from "react";
import { notFound } from "next/navigation";
import { actions } from "@/lib/data";
import DraftView from "@/components/DraftView";

export async function generateStaticParams() {
  return actions.drafts.map((d) => ({ id: d.id }));
}

// The URL param is read inside <Suspense> so navigation stays instant (Next.js 16 guidance).
export default function DraftPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense fallback={<p className="text-sm text-neutral-500">Loading draft…</p>}>
      <DraftContent params={params} />
    </Suspense>
  );
}

async function DraftContent({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const d = actions.drafts.find((x) => x.id === id);
  if (!d) notFound();
  return (
    <div className="space-y-4">
      <div>
        <Link href="/actions" className="text-sm text-neutral-500 hover:underline">← Action plan</Link>
        <h1 className="text-xl font-semibold tracking-tight mt-1">{d.title}</h1>
        <p className="text-sm text-neutral-600 mt-1 max-w-3xl">{d.purpose}</p>
      </div>
      <DraftView draft={d} />
    </div>
  );
}
