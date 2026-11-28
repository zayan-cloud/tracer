"use client";
// Export / import / clear for the human decisions, shown under the Approvals log.
import { useRef, useState } from "react";
import { exportApprovals, importApprovals, useApprovals } from "@/lib/approvals";

export default function ApprovalsBackup() {
  const { decisions, log, clearAll, ready } = useApprovals();
  const file = useRef<HTMLInputElement>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [confirmClear, setConfirmClear] = useState(false);
  const n = ready ? Object.keys(decisions).length : 0;

  function download() {
    const blob = new Blob([exportApprovals()], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `tracer-approvals-${new Date().toISOString().slice(0, 10)}.json`;
    a.click();
    URL.revokeObjectURL(a.href);
    setMsg({ ok: true, text: `Exported ${n} decision${n === 1 ? "" : "s"}.` });
  }

  async function onFile(e: React.ChangeEvent<HTMLInputElement>) {
    const f = e.target.files?.[0];
    e.target.value = "";
    if (!f) return;
    const r = importApprovals(await f.text());
    setMsg(r.ok
      ? { ok: true, text: `Imported: ${r.added} new, ${r.updated} updated. ${r.total} decisions in total.` }
      : { ok: false, text: r.error });
  }

  return (
    <div className="border-t border-neutral-100 mt-3 pt-3 space-y-2">
      <div className="text-xs text-neutral-600">
        <b className="tabular-nums">{n}</b> decision{n === 1 ? "" : "s"} saved in this browser. They survive a reload; export them to keep a copy or move them to another computer.
      </div>
      <div className="flex flex-wrap gap-2">
        <button onClick={download} disabled={n === 0}
                className="text-xs px-2.5 py-1 rounded border border-neutral-300 hover:bg-neutral-50 disabled:opacity-40 disabled:cursor-not-allowed">Export JSON</button>
        <button onClick={() => file.current?.click()} className="text-xs px-2.5 py-1 rounded border border-neutral-300 hover:bg-neutral-50">Import JSON</button>
        <input ref={file} type="file" accept="application/json,.json" className="hidden" onChange={onFile} aria-label="Import approvals file" />
        {log.length > 0 && !confirmClear && (
          <button onClick={() => setConfirmClear(true)} className="text-xs px-2.5 py-1 rounded text-neutral-500 hover:text-red-700 hover:underline ml-auto">Clear all</button>
        )}
      </div>
      {confirmClear && (
        <div className="text-xs bg-red-50 border border-red-200 rounded p-2">
          Delete all {n} decisions and the log from this browser? Export first if you want to keep them.
          <div className="flex gap-2 mt-1.5">
            <button onClick={() => { clearAll(); setConfirmClear(false); setMsg({ ok: true, text: "All decisions cleared." }); }}
                    className="px-2 py-0.5 rounded bg-red-600 text-white">Clear {n} decisions</button>
            <button onClick={() => setConfirmClear(false)} className="px-2 py-0.5 rounded border border-neutral-300 bg-white">Keep them</button>
          </div>
        </div>
      )}
      {msg && <div role="status" className={`text-xs ${msg.ok ? "text-emerald-700" : "text-red-700"}`}>{msg.text}</div>}
    </div>
  );
}
