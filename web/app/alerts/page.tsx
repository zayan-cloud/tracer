import { actions, alerts } from "@/lib/data";
import AlertsBoard from "@/components/AlertsBoard";

const plus = (d: string, n: number) => new Date(new Date(d + "T00:00:00Z").getTime() + n * 864e5).toISOString().slice(0, 10);

const MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];

/** Stage 1 month from the registrar quote Tracer found (e.g. "proposed March 2027"), if any. */
function stage1(): { label: string; date: string } | null {
  const m = actions.plan?.target?.quote.match(/\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+(20\d\d)/i);
  if (!m) return null;
  const mo = MONTHS.indexOf(m[1].toLowerCase()) + 1;
  return { label: `Stage 1 (${m[1][0].toUpperCase()}${m[1].slice(1, 3).toLowerCase()} ${m[2]})`, date: `${m[2]}-${String(mo).padStart(2, "0")}-01` };
}

export default function AlertsPage() {
  const a = alerts.as_of;
  const s1 = stage1();
  const presets = [
    { label: "Snapshot (today)", date: a },
    { label: "+30 days", date: plus(a, 30) },
    { label: "+60 days", date: plus(a, 60) },
    { label: "+90 days", date: plus(a, 90) },
    ...(s1 ? [s1] : []),
  ];
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Alerts: what turns red, and when</h1>
        <p className="text-sm text-neutral-600 mt-1 max-w-3xl">
          Every dated obligation Tracer found in the records: calibrations, supplier certificates and re-evaluations,
          welder qualifications, open NCRs and corrective actions. Pick a date to see the picture then.
        </p>
        <p className="text-xs text-neutral-500 mt-1 max-w-3xl">{alerts.rule} {alerts.assumption}</p>
      </div>
      <AlertsBoard items={alerts.items} asOf={a} kinds={alerts.kinds} presets={presets} />
    </div>
  );
}
