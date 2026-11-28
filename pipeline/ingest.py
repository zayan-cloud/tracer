"""Floor 1: crawl the data room.

    python -m pipeline.ingest [--no-llm]

For every file: hash it, check it against the manifest, apply the privacy/scope gate,
extract text with locations, transcribe scans/photos with Claude vision (if a key is
set), classify it, detect its language. Then build document control.

Writes (committed, short quotes only):
    out/inventory.json    one entry per file
    out/doc_control.json  version chains, duplicates, numbering, skipped files
    out/coverage.json     what was parsed, what was skipped and why
Writes (local only, gitignored):
    out/text/<sha>.json   full extracted text segments for Floor 2
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

from . import classify as clf
from . import config, doc_control, llm, ocr
from .extractors import IMAGE_EXT, extract

TEXT_DIR = config.OUT_DIR / "text"
MEDIA = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".gif": "image/gif",
         ".webp": "image/webp", ".pdf": "application/pdf"}


def doc_control_min_chars(ex) -> int:
    """Below this many real characters per page, a PDF is really a picture (scan, chart)."""
    return 40 * max(1, ex.meta.get("pages") or 1)


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_manifest() -> dict[str, dict]:
    if not config.MANIFEST.exists():
        return {}
    with config.MANIFEST.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    prefix = config.DATA_DIR.name + "/"
    return {r["path"][len(prefix):] if r["path"].startswith(prefix) else r["path"]: r for r in rows}


def _short(s: str, n: int = 160) -> str:
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def _vision_segments(text: str) -> list[dict]:
    """Split a vision transcript into segments with page/line locations."""
    segs, page = [], None
    for i, line in enumerate(text.splitlines(), start=1):
        m = re.match(r"=+\s*page\s+(\d+)\s*=+", line.strip(), re.I)
        if m:
            page = int(m.group(1))
            continue
        if line.strip():
            loc = f"p.{page} line {i} (vision)" if page else f"line {i} (vision)"
            segs.append({"loc": loc, "text": line.strip()})
    return segs


def _title(ex_segments: list[dict], name: str) -> str:
    for s in ex_segments:
        if s["loc"].startswith(("header", "footer", "sheet", "row", "segment", "event")):
            continue
        t = s["text"].lstrip("# ").strip()
        if len(t) >= 4 and not t.lower().startswith(("from:", "to:", "date:", "cc:")):
            return _short(t, 120)
    for s in ex_segments:
        if s["loc"].startswith("header Subject"):
            return _short(s["text"].replace("Subject:", ""), 120)
    for s in ex_segments:
        if s["loc"].startswith("sheet"):
            return _short(s["text"], 120)
    return name


def run(use_llm: bool = True) -> dict:
    t0 = time.time()
    if not config.DATA_DIR.exists():
        sys.exit(f"Data folder not found: {config.DATA_DIR}")
    manifest = load_manifest()
    files = sorted(p for p in config.DATA_DIR.rglob("*") if p.is_file())
    # Backboard is only called when it is the chosen vision engine (classification fallback too).
    llm_on = use_llm and config.has_api_key() and config.VISION_ENGINE == "backboard"
    print(f"Tracer ingest | data: {config.DATA_DIR} | as_of {config.AS_OF} | "
          f"scans/photos: {config.VISION_ENGINE}{'' if ocr.available() or config.VISION_ENGINE != 'ocr' else ' (NOT INSTALLED)'}"
          f" | LLM: {'on' if llm_on else 'off'}")
    print(f"Found {len(files)} files; manifest lists {len(manifest)}.\n")

    TEXT_DIR.mkdir(parents=True, exist_ok=True)
    entries, extracted = [], {}

    # ---- pass 1: hash, gate, extract, vision
    for i, path in enumerate(files, start=1):
        rel = path.relative_to(config.DATA_DIR).as_posix()
        sha = sha256_of(path)
        size = path.stat().st_size
        m = manifest.get(rel)
        e = {
            "id": f"F{i:03d}", "path": rel, "folder": rel.split("/")[0] if "/" in rel else "(root)",
            "name": path.name, "ext": path.suffix.lower(), "bytes": size, "sha256": sha,
            "manifest": "not_in_manifest" if m is None else ("match" if m["sha256"] == sha else "hash_mismatch"),
            "status": None, "skip_reason": None, "category": None, "subtype": None, "confidence": None,
            "classified_by": None, "language": None, "text_source": "none", "verified": False,
        }
        gate = clf.scope_gate(rel)
        if gate:
            llm.block(sha)
            e.update(status=gate["status"], skip_reason=gate["reason"], category=gate["category"],
                     subtype=gate["subtype"], confidence=1.0, classified_by="rule:scope_gate")
            entries.append(e)
            print(f"  [{i:3d}] SKIP  {rel}  ({gate['status'].replace('skipped_', '')})")
            continue

        ex = extract(path)
        e["parse_log"] = ex.log[:10]
        extracted[rel] = (ex, list(ex.segments))
        e["_path"] = path
        entries.append(e)

    # ---- boilerplate: lines repeated across many files (e.g. a standard footer)
    line_df = Counter()
    for ex, segs in extracted.values():
        line_df.update({ln.strip() for s in segs for ln in s["text"].splitlines() if len(ln.strip()) > 25})
    n_docs = max(1, len(extracted))
    boilerplate = {l for l, c in line_df.items() if c / n_docs >= config.BOILERPLATE_SHARE}

    def real_chars(segs) -> int:
        t = "\n".join(s["text"] for s in segs)
        for b in boilerplate:
            t = t.replace(b, " ")
        return len(re.sub(r"\s", "", t))

    # ---- pass 1b: scans and photos go to vision (also PDFs whose only text is boilerplate)
    for i, e in enumerate(entries, start=1):
        if e["status"] is not None:
            continue
        rel, path = e["path"], e.pop("_path")
        sha = e["sha256"]
        ex, segs = extracted[rel]
        vision_lang = None
        whole_scan = ex.kind == "image" or (ex.kind == "pdf" and (
            (ex.needs_vision and len(ex.needs_vision) == ex.meta.get("pages", 0))
            or real_chars(segs) < doc_control_min_chars(ex)))
        partial_scan = ex.kind == "pdf" and ex.needs_vision and not whole_scan
        if (whole_scan or partial_scan) and path.suffix.lower() in MEDIA:
            res = ores = None
            if config.VISION_ENGINE == "backboard" and llm_on:
                res = llm.vision_transcribe(path, sha, MEDIA[path.suffix.lower()], rel)
            if res is None and config.VISION_ENGINE in ("ocr", "backboard") and ocr.available():
                ores = ocr.ocr_file(path, sha)   # local; also the fallback if Backboard fails
            if res:
                vsegs = _vision_segments(res["text"])
                segs = vsegs if whole_scan else segs + vsegs
                vision_lang = res["language"]
                e["text_source"] = f"vision:{res['model']}" if whole_scan else f"native+vision:{res['model']}"
                e["status"] = "parsed_vision"
            elif ores and ores["lines"]:
                osegs = [{"loc": l["loc"], "text": l["text"]} for l in ores["lines"]]
                segs = osegs if whole_scan else segs + osegs
                e["text_source"] = f"ocr:{ores['engine']}" if whole_scan else f"native+ocr:{ores['engine']}"
                e["status"] = "parsed_ocr"
                e["ocr"] = {k: ores[k] for k in ("mean_conf", "low_conf_lines", "skew_deg")}
            elif whole_scan and ores is not None:
                e["status"] = "ocr_no_text"
                e["text_source"] = f"ocr:{ores['engine']}"
            elif whole_scan:
                e["status"] = "needs_vision"
            else:
                e["status"] = "parsed"
                e["text_source"] = "native (some scanned pages pending vision)"
        if e["status"] is None:
            e["status"] = "parsed" if segs else ("error" if ex.log else "empty")
            e["text_source"] = "native" if segs else "none"
        e["_vision_lang"] = vision_lang
        extracted[rel] = (ex, segs)
        print(f"  [{i:3d}] {e['status'][:6].upper():6s} {rel}  ({len(segs)} segments)")

    # Boilerplate can also sit inside a longer segment (e.g. an Excel cell "col1: <footer>").
    bp_sorted = sorted(boilerplate, key=len, reverse=True)
    # Lines shared by several files (company name, letterhead) are never a document's title.
    frequent = {l for l, c in line_df.items() if c >= 3}

    def strip_bp(t: str) -> str:
        removed = False
        for b in bp_sorted:
            if b in t:
                t = t.replace(b, " ")
                removed = True
        if removed:
            # Only where boilerplate was cut out: drop the label it leaves behind
            # ("Action: <footer>" -> ""). Elsewhere an empty label is evidence
            # (e.g. "Root Cause:" left blank on an NCR) and must stay.
            t = re.sub(r"\b(col\d+|[A-Za-z ]{1,20}):\s*(?=\||$)", "", t)
        return t.strip(" |	")

    def ocr_is_boilerplate(t: str) -> bool:
        """OCR misreads letters ('creatod tor'), so compare OCR lines to boilerplate fuzzily."""
        from difflib import SequenceMatcher

        low = t.lower()
        for b in bp_sorted:
            bl = b.lower()
            # the OCR line may be a cut-off piece of the boilerplate: compare with the best window
            n = len(low)
            if n < 25 or n > len(bl) + 10:
                continue
            best = max(SequenceMatcher(None, low, bl[i:i + n]).ratio() for i in range(0, max(1, len(bl) - n + 1), 4))
            if best >= 0.8:
                return True
        return False

    # ---- pass 2: classify, language, metadata, save text
    clean_text, head_text = {}, {}
    for e in entries:
        if e["status"].startswith("skipped"):
            continue
        ex, segs = extracted[e["path"]]
        segs = [{"loc": s["loc"], "text": strip_bp(s["text"])} for s in segs]
        segs = [s for s in segs if s["text"]
                and not (s["loc"].endswith("(ocr)") and ocr_is_boilerplate(s["text"]))]
        full = "\n".join(s["text"] for s in segs)
        clean_text[e["path"]] = full
        head = "\n".join(s["text"] for s in segs[:4] if not s["loc"].startswith("footer"))
        head_text[e["path"]] = head
        if e["status"] == "parsed" and len(re.sub(r"\s", "", full)) < 15 and not ex.needs_vision:
            e["status"], e["skip_reason"] = "empty", "No content beyond boilerplate."
        # A photo "has text" if at least one line is confidently read and has a real word in it
        # (e.g. a torn carton label reading only "MADE IN" is evidence, not noise).
        has_text = any("[?]" not in s["text"] and len(re.findall(r"[A-Za-zÀ-ÿ]", s["text"])) >= 3
                       for s in segs if s["loc"].endswith("(ocr)"))
        if e["status"] in ("parsed_ocr", "ocr_no_text") and not has_text:
            e["status"] = "ocr_no_text"
            e["skip_reason"] = ("Photo/scan with no legible text. What it shows must be described "
                                "and confirmed by a person.")
        c = clf.classify(e["path"], full, e["sha256"], use_llm=llm_on)
        e.update(category=c["category"], subtype=c["subtype"], confidence=c["confidence"],
                 classified_by=c["classified_by"])
        vl = e.pop("_vision_lang", None)
        e["language"] = vl if vl and vl != "unknown" else clf.detect_language(full)
        ver = doc_control.parse_version(e["name"], head)
        e["doc_number"] = doc_control.doc_number(e["name"], head if e["category"] in ("Manual", "Procedure", "Policy") else "")
        e.update(ver)
        # Keep the exact line that carries the document's own status label, as evidence.
        sm = next((ln for ln in head.splitlines() if re.search(r"\bdraft\b|not approved|\bfinal\b", ln, re.I)), None)
        e["status_quote"] = _short(sm, 160) if sm else None
        e["title"] = _title([s for s in segs if s["text"].strip() not in frequent], e["name"])
        meta = ex.meta or {}
        e["author"] = meta.get("author") or meta.get("pdf_author") or meta.get("from") or None
        e["created"] = (meta.get("created") or meta.get("pdf_created") or meta.get("date") or "")[:25] or None
        e["pages"] = meta.get("pages")
        e["sheets"] = meta.get("sheets")
        e["chars"] = len(full)
        e["signals"] = [{"type": s["type"], "loc": s["loc"], "quote": _short(s["quote"], 200)} for s in ex.signals][:20]
        if ex.kind == "eml":
            e["email"] = {k: meta.get(k) for k in ("from", "to", "cc", "date", "subject")}
            e["email"]["attachments"] = [a["filename"] for a in meta.get("attachments", [])] + meta.get("attachments_mentioned", [])
        if ex.kind == "image" and meta.get("exif_datetime"):
            e["exif_datetime"] = meta["exif_datetime"]
        # Full text stays local (gitignored) for Floor 2.
        (TEXT_DIR / f"{e['sha256'][:16]}.json").write_text(json.dumps({
            "path": e["path"], "sha256": e["sha256"], "language": e["language"], "text_source": e["text_source"],
            "segments": segs, "tables": ex.tables, "meta": meta}, ensure_ascii=False, default=str), encoding="utf-8")
    for e in entries:
        e.pop("_vision_lang", None)

    dc = doc_control.build(entries, clean_text, head_text)
    coverage = build_coverage(entries, manifest, files, boilerplate, time.time() - t0)

    config.OUT_DIR.mkdir(exist_ok=True)
    (config.OUT_DIR / "inventory.json").write_text(json.dumps(entries, indent=1, ensure_ascii=False), encoding="utf-8")
    (config.OUT_DIR / "doc_control.json").write_text(json.dumps(dc, indent=1, ensure_ascii=False), encoding="utf-8")
    (config.OUT_DIR / "coverage.json").write_text(json.dumps(coverage, indent=1, ensure_ascii=False), encoding="utf-8")
    print_report(coverage, dc)
    return coverage


def build_coverage(entries, manifest, files, boilerplate, seconds) -> dict:
    st = Counter(e["status"] for e in entries)
    total = len(entries)
    parsed = st["parsed"] + st["parsed_vision"] + st["parsed_ocr"]
    on_disk = {e["path"] for e in entries}
    ocr_entries = [e for e in entries if e["status"] == "parsed_ocr"]
    return {
        "as_of": config.AS_OF.isoformat(),
        "total_files": total,
        "parsed": parsed,
        "parsed_native": st["parsed"],
        "parsed_vision": st["parsed_vision"],
        "parsed_ocr": st["parsed_ocr"],
        "ocr_low_confidence_lines": sum(e["ocr"]["low_conf_lines"] for e in ocr_entries),
        "ocr_no_text": st["ocr_no_text"],
        "ocr_no_text_files": [e["path"] for e in entries if e["status"] == "ocr_no_text"],
        "needs_vision": st["needs_vision"],
        "empty": st["empty"],
        "errors": st["error"],
        "skipped": {k.replace("skipped_", ""): v for k, v in st.items() if k.startswith("skipped")},
        "skipped_files": [{"path": e["path"], "reason": e["skip_reason"]} for e in entries if e["status"].startswith("skipped")],
        "needs_vision_files": [e["path"] for e in entries if e["status"] == "needs_vision"],
        "error_files": [{"path": e["path"], "log": e.get("parse_log")} for e in entries if e["status"] == "error"],
        "empty_files": [e["path"] for e in entries if e["status"] == "empty"],
        "by_category": dict(Counter(e["category"] for e in entries).most_common()),
        "by_language": dict(Counter(e["language"] for e in entries if e["language"]).most_common()),
        "by_extension": dict(Counter(e["ext"] for e in entries).most_common()),
        "manifest": {
            "listed": len(manifest),
            "hash_match": sum(e["manifest"] == "match" for e in entries),
            "hash_mismatch": [{"path": e["path"], "bytes": e["bytes"],
                               "manifest_bytes": int(manifest[e["path"]]["bytes"]),
                               "delta": e["bytes"] - int(manifest[e["path"]]["bytes"])}
                              for e in entries if e["manifest"] == "hash_mismatch"],
            "not_in_manifest": [e["path"] for e in entries if e["manifest"] == "not_in_manifest"],
            "missing_on_disk": sorted(set(manifest) - on_disk),
        },
        "boilerplate_lines_ignored": sorted(_short(b, 120) for b in boilerplate),
        "llm_usage": llm.run_usage(),
        "seconds": round(seconds, 1),
    }


def print_report(cov: dict, dc: dict) -> None:
    line = "=" * 72
    print(f"\n{line}\nCOVERAGE REPORT (as of {cov['as_of']})\n{line}")
    sk = cov["skipped"]
    print(f"{cov['parsed']}/{cov['total_files']} parsed "
          f"({cov['parsed_native']} native text, {cov['parsed_ocr']} local OCR, {cov['parsed_vision']} via vision)")
    if cov["parsed_ocr"]:
        print(f"   OCR lines below confidence threshold (marked [?]): {cov['ocr_low_confidence_lines']}")
    if cov["ocr_no_text"]:
        print(f"{cov['ocr_no_text']} photos/scans with no legible text (a person must review):")
        for p in cov["ocr_no_text_files"]:
            print(f"   - {p}")
    if cov["needs_vision"]:
        print(f"{cov['needs_vision']} scans/photos not read (no OCR engine / vision available)")
    print(f"{sum(sk.values())} skipped: " + ", ".join(f"{v} {k}" for k, v in sk.items()))
    for s in cov["skipped_files"]:
        print(f"   - {s['path']}: {s['reason']}")
    if cov["empty"]:
        print(f"{cov['empty']} empty: {', '.join(cov['empty_files'])}")
    print(f"{cov['errors']} errors" + ("".join(f"\n   - {x['path']}: {x['log']}" for x in cov["error_files"])))
    mf = cov["manifest"]
    if mf["hash_mismatch"]:
        deltas = Counter((x["path"].rsplit(".", 1)[-1].lower(), x["delta"]) for x in mf["hash_mismatch"])
        print("Integrity: files that differ from the manifest (type, bytes added -> count):")
        for (ext, d), n in deltas.most_common():
            print(f"   .{ext} {d:+,} bytes -> {n} files")
        print("   A constant size difference points to a metadata stamp added after the manifest; "
              "content cannot be confirmed against the manifest.")
    print(f"Manifest: {mf['hash_match']}/{mf['listed']} hashes match; "
          f"{len(mf['hash_mismatch'])} mismatched, {len(mf['not_in_manifest'])} not listed, "
          f"{len(mf['missing_on_disk'])} missing on disk")
    print("By category: " + ", ".join(f"{k} {v}" for k, v in cov["by_category"].items()))
    print("By language: " + ", ".join(f"{k} {v}" for k, v in cov["by_language"].items()))
    u = cov["llm_usage"]
    print(f"LLM: {u['calls']} calls, {u['cache_hits']} cache hits, {u['input_tokens']:,} in / "
          f"{u['output_tokens']:,} out tokens, ${u['cost_usd']:.4f}   ({cov['seconds']}s)")

    s = dc["summary"]
    print(f"\n{line}\nDOCUMENT CONTROL SUMMARY\n{line}")
    print(f"{s['version_chains']} version chains ({s['chains_with_flags']} flagged), "
          f"{s['exact_duplicate_sets']} exact-duplicate sets, {s['near_duplicate_pairs']} near-duplicate pairs")
    print(f"{s['controlled_documents']} controlled documents (manual/policy/procedures), "
          f"{s['controlled_drafts']} still DRAFT; {s['referenced_but_missing']} referenced but missing")
    for series, info in dc["numbering"].items():
        print(f"  {series}: present {', '.join(info['present'])}")
        if info["referenced_but_missing"]:
            print(f"      referenced but missing: {', '.join(info['referenced_but_missing'])}")
        if info["unexplained_gaps"]:
            print(f"      unexplained gaps: {', '.join(info['unexplained_gaps'])}")
    print("Findings (proposed, need human review):")
    for f in dc["findings"]:
        print(f"  {f['id']} [{f['severity_hint']}] {f['title']}")
        print(f"        {_short(f['detail'], 200)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Tracer Floor 1: crawl the data room")
    ap.add_argument("--no-llm", action="store_true", help="rules only; no Claude calls")
    args = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    run(use_llm=not args.no_llm)
