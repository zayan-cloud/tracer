import Link from "next/link";
import { equipment } from "@/lib/data";
import { Card } from "@/components/ui";
import { EQ_COLOR, StatusDonut } from "@/components/Equipment";
import EquipmentBrowser from "@/components/EquipmentBrowser";

export default function EquipmentPage() {
  const c = equipment.counts;
  const tracked = c.overdue + c.due_soon + c.ok + c.never;
  const top = equipment.instruments.filter((i) => i.rank && i.rank <= 3).sort((a, b) => (a.rank ?? 0) - (b.rank ?? 0));
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Equipment: calibration status and priorities</h1>
        <p className="text-sm text-neutral-600 mt-1 max-w-3xl">
          Every measuring instrument in the calibration register, checked against today ({equipment.as_of}) and against
          the records that show where it was used.
        </p>
      </div>
      <div className="grid md:grid-cols-[auto_1fr] gap-4">
        <Card className="p-4">
          <h2 className="font-medium mb-3">Status</h2>
          <StatusDonut counts={c} />
        </Card>
        <Card className="p-4 border-red-200 bg-red-50/60 min-w-0">
          <div className="flex items-baseline gap-2 flex-wrap">
            <span className="text-3xl font-semibold tabular-nums text-red-700">{c.overdue + c.never}</span>
            <span className="text-sm font-medium text-red-800">of {tracked} instruments cannot be trusted today</span>
          </div>
          <p className="text-sm text-neutral-700 mt-1">
            {c.overdue} are past their calibration due date and {c.never} has never been calibrated. Anything measured
            with them since then cannot be shown to be correct.
          </p>
          <div className="text-[11px] uppercase tracking-wide text-neutral-500 mt-3 mb-1">Fix first</div>
          <ol className="space-y-1.5">
            {top.map((i) => (
              <li key={i.id} className="flex gap-2 items-start text-sm">
                <span className="w-5 h-5 rounded-full text-[11px] font-semibold text-white flex items-center justify-center shrink-0 mt-px"
                      style={{ background: EQ_COLOR[i.status] }}>{i.rank}</span>
                <span className="min-w-0">
                  <Link href={`#${i.id}`} className="font-medium hover:underline">{i.id}</Link>{" "}
                  <span className="text-neutral-600">{i.name}</span>
                  <span className="block text-xs text-neutral-600">{i.why.split(" · ").slice(0, 2).join(" · ")}</span>
                </span>
              </li>
            ))}
          </ol>
        </Card>
      </div>
      <EquipmentBrowser instruments={equipment.instruments} asOf={equipment.as_of} method={equipment.method} />
    </div>
  );
}
