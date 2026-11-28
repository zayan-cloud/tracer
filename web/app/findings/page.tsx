import { findings, verified } from "@/lib/data";
import FindingsBrowser from "@/components/FindingsBrowser";

export default function FindingsPage() {
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Findings</h1>
        <p className="text-sm text-neutral-600">
          Each finding shows what a document claims next to what the primary evidence shows. All are proposed by
          rules; approve, edit or reject each one. Decisions are saved in this browser with who and when.
        </p>
      </div>
      <FindingsBrowser findings={findings} verified={verified} />
    </div>
  );
}
