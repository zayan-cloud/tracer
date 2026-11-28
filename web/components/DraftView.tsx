"use client";
// One evidence-filled draft (CAR response or 8D). It stays a DRAFT until a person approves it,
// and approving it does not close the finding: that needs evidence the action was done.
import Link from "next/link";
import { useState } from "react";
import type { Draft, DraftBlock } from "@/lib/data";
import { fileName } from "@/lib/data";
import { readApprovals, useApprovals } from "@/lib/approvals";
import { Card, EvidenceList } from "@/components/ui";
import { ReviewerDialog } from "@/components/FindingsBrowser";

const BLOCK: Record<DraftBlock["kind"], { label: string; hint: string; box: string; tag: string }> = {
  fact: { label: "From the records", hint: "quoted from a file", box: "bg-white border-neutral-200", tag: "bg-neutral-100 text-neutral-700" },
  warning: { label: "Problem", hint: "must be fixed first", box: "bg-red-50/60 border-red-200", tag: "bg-red-600 text-white" },
  proposal: { label: "Proposed", hint: "from a finding's suggested action", box: "bg-sky-50/60 border-sky-200", tag: "bg-sky-700 text-white" },
  todo: { label: "To complete", hint: "a person fills this in", box: "bg-amber-50/60 border-amber-300 border-dashed", tag: "bg-amber-500 text-amber-950" },
};

export function DraftStatus({ draft }: { draft: Draft }) {
  const { decisions, ready } = useApprovals();
  const d = ready ? decisions[`draft:${draft.ref}`] : undefined;
  if (d?.decision === "approved")
    return <span className="text-[11px] px-2 py-0.5 rounded bg-emerald-600 text-white font-medium whitespace-nowrap">approved by {d.by}</span>;
  if (d?.decision === "rejected")
    return <span className="text-[11px] px-2 py-0.5 rounded bg-red-600 text-white font-medium whitespace-nowrap">changes requested</span>;
  return <span className="text-[11px] px-2 py-0.5 rounded bg-amber-500 text-amber-950 font-medium whitespace-nowrap">DRAFT · not approved</span>;
}

function asText(d: Draft): string {
  const lines = [d.title, "Status: DRAFT prepared by Tracer from company records (rules, no AI). Must be completed and approved by a person.", ""];
  for (const [k, v] of d.header) lines.push(`${k}: ${v}`);
  for (const s of d.sections) {
    lines.push("", s.heading.toUpperCase());
    for (const b of s.blocks) {
      lines.push(`- [${BLOCK[b.kind].label}] ${b.text}`);
      for (const e of b.evidence) lines.push(`    "${e.quote}" (${fileName(e.source_file)}, ${e.loc})`);
    }
  }
  return lines.join("\n");
}

export default function DraftView({ draft }: { draft: Draft }) {
  const { decisions, decide, undo, setReviewer, ready } = useApprovals();
  const [pending, setPending] = useState<null | (() => void)>(null);
  const [copied, setCopied] = useState(false);
  const key = `draft:${draft.ref}`;
  const d = ready ? decisions[key] : undefined;
  const todos = draft.sections.reduce((n, s) => n + s.blocks.filter((b) => b.kind === "todo").length, 0);

  const act = (decision: "approved" | "rejected") => {
    const run = () => decide(key, decision, { status: "DRAFT" }, { status: decision === "approved" ? "approved draft" : "changes requested" });
    if (readApprovals().reviewer.trim()) run();
    else setPending(() => run);
  };

  return (
    <div className="space-y-4">
      <Card className={`p-4 ${d?.decision === "approved" ? "border-emerald-300" : d?.decision === "rejected" ? "border-red-200" : "border-amber-300"}`}>
        <div className="flex flex-wrap items-center gap-3">
          <DraftStatus draft={draft} />
          <p className="text-sm text-neutral-700 flex-1 min-w-[14rem]">
            {d?.decision === "approved"
              ? <>Approved by <b>{d.by}</b> on {new Date(d.at).toLocaleString()}. The linked findings stay open until there is evidence the actions were done.</>
              : d?.decision === "rejected"
                ? <>{d.by} asked for changes. Copy the text, edit it, then approve the final version.</>
                : <>Prepared by rules from company records, with no AI. {todos} part{todos === 1 ? "" : "s"} must be completed by a person before it is sent.</>}
          </p>
          <div className="flex flex-wrap gap-2">
            {d ? (
              <button onClick={() => undo(key)} className="text-sm px-3 py-1.5 rounded border border-neutral-300 bg-white hover:bg-neutral-50">Undo</button>
            ) : (
              <>
                <button onClick={() => act("approved")} className="text-sm px-3 py-1.5 rounded bg-emerald-700 text-white hover:bg-emerald-800">Approve draft</button>
                <button onClick={() => act("rejected")} className="text-sm px-3 py-1.5 rounded border border-neutral-300 bg-white hover:bg-neutral-50">Request changes</button>
              </>
            )}
            <button onClick={async () => { await navigator.clipboard.writeText(asText(draft)); setCopied(true); setTimeout(() => setCopied(false), 1500); }}
                    className="text-sm px-3 py-1.5 rounded border border-neutral-300 bg-white hover:bg-neutral-50">{copied ? "Copied" : "Copy as text"}</button>
          </div>
        </div>
      </Card>

      <ul className="flex flex-wrap gap-x-4 gap-y-1.5 text-xs text-neutral-600" aria-label="Key">
        {(Object.keys(BLOCK) as DraftBlock["kind"][]).map((k) => (
          <li key={k} className="flex items-center gap-1.5">
            <span className={`text-[10px] uppercase tracking-wide px-1.5 py-px rounded ${BLOCK[k].tag}`}>{BLOCK[k].label}</span>{BLOCK[k].hint}
          </li>
        ))}
      </ul>

      <Card className="p-4">
        <dl className="grid sm:grid-cols-[10rem_1fr] gap-x-4 gap-y-1.5 text-sm">
          {draft.header.map(([k, v, e]) => (
            <div key={k} className="contents">
              <dt className="text-neutral-500">{k}</dt>
              <dd className="min-w-0 break-words">{v}{e && <span className="text-xs text-neutral-400"> · {fileName(e.source_file)}, {e.loc}</span>}</dd>
            </div>
          ))}
        </dl>
      </Card>

      {draft.sections.map((s) => (
        <section key={s.heading} className="space-y-2">
          <h2 className="font-medium pt-1">{s.heading}</h2>
          {s.blocks.map((b, i) => (
            <div key={i} className={`border rounded-lg p-3 ${BLOCK[b.kind].box}`}>
              <div className="flex flex-wrap items-start gap-2">
                <span className={`text-[10px] uppercase tracking-wide px-1.5 py-0.5 rounded shrink-0 ${BLOCK[b.kind].tag}`}>{BLOCK[b.kind].label}</span>
                <p className="text-sm flex-1 min-w-0 basis-60">{b.text}</p>
                {b.findings && b.findings.length > 0 && (
                  <span className="text-xs text-neutral-500 shrink-0">
                    {b.findings.map((f, n) => <span key={f}>{n > 0 && ", "}<Link href={`/findings#${f}`} className="hover:underline">{f}</Link></span>)}
                  </span>
                )}
              </div>
              {b.evidence.length > 0 && <div className="mt-2"><EvidenceList items={b.evidence} /></div>}
            </div>
          ))}
        </section>
      ))}

      {pending && (
        <ReviewerDialog onCancel={() => setPending(null)}
                        onSave={(name) => { setReviewer(name); const a = pending; setPending(null); setTimeout(a, 0); }} />
      )}
    </div>
  );
}
