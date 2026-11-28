"use client";
import { useState } from "react";

export type Row = {
  id: string; path: string; name: string; folder: string; category: string; subtype: string; status: string;
  language: string | null; text_source: string; version: string | null; status_label: string | null; reason: string | null;
};

const STATUS: Record<string, string> = {
  parsed: "text", parsed_ocr: "OCR", parsed_vision: "vision", ocr_no_text: "photo: review",
  skipped_privacy: "skipped: privacy", skipped_junk: "skipped: junk", skipped_legacy: "skipped: legacy",
  skipped_excluded: "skipped: excluded", empty: "empty", error: "error", needs_vision: "not read",
};

export default function InventoryTable({ rows }: { rows: Row[] }) {
  const [cat, setCat] = useState("all");
  const [folder, setFolder] = useState("all");
  const [q, setQ] = useState("");
  const cats = [...new Set(rows.map((r) => r.category))].sort();
  const folders = [...new Set(rows.map((r) => r.folder))].sort();
  const list = rows.filter((r) => (cat === "all" || r.category === cat) && (folder === "all" || r.folder === folder) &&
    (!q || (r.path + r.subtype).toLowerCase().includes(q.toLowerCase())));
  return (
    <div className="bg-white border border-neutral-200 rounded-lg">
      <div className="p-3 flex flex-wrap gap-2 text-sm border-b border-neutral-100">
        <select value={folder} onChange={(e) => setFolder(e.target.value)} className="border border-neutral-300 rounded px-2 py-1">
          <option value="all">All folders</option>{folders.map((f) => <option key={f}>{f}</option>)}
        </select>
        <select value={cat} onChange={(e) => setCat(e.target.value)} className="border border-neutral-300 rounded px-2 py-1">
          <option value="all">All types</option>{cats.map((c) => <option key={c}>{c}</option>)}
        </select>
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search file name" className="border border-neutral-300 rounded px-2 py-1 flex-1 min-w-[10rem]" />
        <span className="text-xs text-neutral-500 self-center">{list.length} of {rows.length}</span>
      </div>
      <div className="max-h-[32rem] overflow-auto overscroll-x-contain">
        <table className="w-full text-xs min-w-[36rem]">
          <thead className="text-left text-neutral-500 sticky top-0 bg-white">
            <tr><th className="p-2">File</th><th>Type</th><th>Read as</th><th>Lang</th><th>Version / label</th></tr>
          </thead>
          <tbody>
            {list.map((r) => (
              <tr key={r.id} className={`border-t border-neutral-100 ${r.status.startsWith("skipped") ? "bg-neutral-50 text-neutral-500" : ""}`}>
                <td className="p-2 break-all"><div className="text-neutral-900">{r.name}</div><div className="text-neutral-400">{r.folder}</div></td>
                <td>{r.category}<div className="text-neutral-400">{r.subtype}</div></td>
                <td title={r.reason ?? ""}>{STATUS[r.status] ?? r.status}</td>
                <td>{r.language ?? "–"}</td>
                <td>{[r.version, r.status_label].filter(Boolean).join(" · ") || "–"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
