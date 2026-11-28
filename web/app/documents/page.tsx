import { coverage, docControl, fileName, inventory } from "@/lib/data";
import { Card, Stat } from "@/components/ui";
import InventoryTable, { type Row } from "@/components/InventoryTable";

export default function DocumentsPage() {
  const rows: Row[] = inventory.map((e) => ({
    id: e.id, path: e.path, name: e.name, folder: e.folder, category: e.category, subtype: e.subtype, status: e.status,
    language: e.language, text_source: e.text_source, version: e.version ?? null, status_label: e.status_label ?? null,
    reason: e.skip_reason,
  }));
  const skipped = docControl.skipped;
  const mismatch = coverage.manifest.hash_mismatch;
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Documents</h1>
        <p className="text-sm text-neutral-600 mt-1 max-w-3xl">Every file in the data room, what Tracer thinks it is, and how it was read. Document control is worked out from the crawl itself.</p>
      </div>
      <section className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <Stat label="Files in data room" value={coverage.total_files} sub={`${coverage.manifest.hash_match}/${coverage.manifest.listed} match the manifest hash`} />
        <Stat label="Read" value={coverage.parsed} sub={`${coverage.parsed_native} native text · ${coverage.parsed_ocr} local OCR`} />
        <Stat label="Photos for a person" value={coverage.ocr_no_text} sub="no legible text; never guessed" />
        <Stat label="Skipped on purpose" value={skipped.length} sub={`${coverage.errors} parse errors`} />
      </section>

      <Card className="p-4 border-emerald-200">
        <h2 className="font-medium">Skipped on purpose: privacy and scope by design</h2>
        <p className="text-sm text-neutral-600 mt-1">
          Decided from the file name and folder <b>before</b> a file is opened. Sensitive files are never read, never
          indexed and never sent to any AI model. They are listed here so nothing disappears silently.
        </p>
        <ul className="mt-3 divide-y divide-neutral-100 text-sm">
          {skipped.map((s) => (
            <li key={s.path} className="py-2 flex flex-col md:flex-row md:gap-4">
              <span className="md:w-80 shrink-0 break-all font-medium">{fileName(s.path)}</span>
              <span className="text-xs text-neutral-500 md:w-28 shrink-0">{s.status.replace("skipped_", "")}</span>
              <span className="text-xs text-neutral-600">{s.reason}</span>
            </li>
          ))}
        </ul>
        {mismatch.length > 0 && (
          <p className="text-xs text-neutral-500 mt-3">
            Integrity: {mismatch.length} images differ from the manifest by a constant {mismatch[0].delta.toLocaleString()} bytes,
            consistent with a metadata stamp added after the manifest. Image content cannot be confirmed against it.
          </p>
        )}
      </Card>

      <section className="grid md:grid-cols-2 gap-4">
        <Card className="p-4">
          <h2 className="font-medium">Version chains</h2>
          <ul className="mt-2 space-y-3">
            {docControl.version_chains.map((c) => (
              <li key={c.key}>
                <div className="text-sm font-medium">{c.key} <span className="text-xs text-neutral-500 font-normal">· {c.category}</span></div>
                <ol className="flex flex-wrap gap-1 mt-1 text-xs">
                  {c.members.map((m, i) => (
                    <li key={m.path} className="flex items-center gap-1">
                      <span className={`px-2 py-0.5 rounded border ${m.path === c.latest ? "border-neutral-800" : "border-neutral-200"} ${m.is_copy ? "border-dashed" : ""}`}>
                        {fileName(m.path)} {m.status_label && <b className={m.status_label === "DRAFT" ? "text-amber-700" : "text-emerald-700"}>{m.status_label}</b>}
                      </span>
                      {i < c.members.length - 1 && <span className="text-neutral-300">→</span>}
                    </li>
                  ))}
                </ol>
                {c.flags.map((f) => <p key={f} className="text-xs text-red-700 mt-1">{f}</p>)}
              </li>
            ))}
          </ul>
        </Card>
        <div className="space-y-4">
          <Card className="p-4">
            <h2 className="font-medium">Procedure numbering</h2>
            {Object.entries(docControl.numbering).map(([series, n]) => (
              <div key={series} className="text-sm mt-2">
                <div><b>{series}</b> present: {Object.keys(n.present).join(", ")}</div>
                {Object.keys(n.referenced_but_missing).length > 0 && (
                  <div className="text-red-700">Referenced but missing: {Object.keys(n.referenced_but_missing).join(", ")}</div>
                )}
              </div>
            ))}
          </Card>
          <Card className="p-4">
            <h2 className="font-medium">Duplicates</h2>
            <ul className="text-sm mt-2 space-y-1">
              {docControl.exact_duplicates.map((d) => (
                <li key={d.sha256}>{fileName(d.keep)} = {d.duplicates.map(fileName).join(", ")} <span className="text-xs text-neutral-500">(identical bytes)</span></li>
              ))}
            </ul>
          </Card>
        </div>
      </section>

      <section>
        <h2 className="font-medium mb-2">Inventory</h2>
        <InventoryTable rows={rows} />
      </section>
    </div>
  );
}
