import { equipment } from "@/lib/data";
import { Card } from "@/components/ui";
import { StatusDonut } from "@/components/Equipment";
import EquipmentBrowser from "@/components/EquipmentBrowser";

export default function EquipmentPage() {
  const c = equipment.counts;
  const top = equipment.instruments.find((i) => i.rank === 1);
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Equipment: calibration status and priorities</h1>
        <p className="text-sm text-neutral-600">
          Every measuring instrument in the calibration register, checked against today ({equipment.as_of}) and against
          the records that show where it was used. Red = overdue, amber = due within {equipment.due_soon_days} days,
          green = OK, grey = never calibrated.
        </p>
      </div>
      <div className="grid md:grid-cols-[auto_1fr] gap-4">
        <Card className="p-4">
          <h2 className="font-medium mb-2">Status</h2>
          <StatusDonut counts={c} />
        </Card>
        <Card className="p-4 flex flex-col justify-center">
          <div className="text-sm text-neutral-700">
            <b className="text-red-700">{c.overdue} of {c.overdue + c.due_soon + c.ok + c.never}</b> instruments are past due and{" "}
            <b>{c.never}</b> has never been calibrated. Anything measured with them since then cannot be shown to be correct.
          </div>
          {top && (
            <div className="mt-3 text-sm">
              <span className="text-neutral-500">Fix first: </span>
              <a href={`#${top.id}`} className="font-medium hover:underline">{top.id} {top.name}</a>
              <div className="text-xs text-neutral-600 mt-0.5">{top.why}</div>
            </div>
          )}
        </Card>
      </div>
      <EquipmentBrowser instruments={equipment.instruments} asOf={equipment.as_of} method={equipment.method} />
    </div>
  );
}
