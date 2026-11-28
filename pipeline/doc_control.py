"""Document control from the crawl (ISO 9001 clause 7.5, "documented information").

Generic rules only:
- exact duplicates (same SHA-256)
- near duplicates / uncontrolled copies (copy markers in the name, or near-identical text)
- version chains: files that are versions of the same document, ordered, with status
  labels (FINAL / DRAFT / RevA ...) checked for contradictions
- document numbering: numbers present, referenced but missing, gaps in a series
- controlled documents (manual, policy, procedures) without number, revision or approval
"""
from __future__ import annotations

import re
from collections import defaultdict
from itertools import combinations
from pathlib import PurePosixPath

from . import config

# Document-number series that identify controlled QMS documents (configurable).
DOC_SERIES = ("QM", "QP", "WI", "SOP", "WPDS", "FRM", "F")
SERIES_RX = re.compile(r"\b(" + "|".join(DOC_SERIES) + r")[- ]?(\d{1,3})\b")
DRAWING_RX = re.compile(r"\b([A-Z]{2,5}-\d{3}-D\d{2})\b")
COPY_MARKERS = re.compile(r"copy[_ -]?of|[_ -]copy\b|shop[_ -]?copy|\(\d\)|[_ -]scan\b|[_ -]R\d\b|[_ -]dup\b", re.I)
MONTHS = "jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec|january|february|march|april|june|july|august|september|october|november|december"
NOISE = re.compile(
    r"\b(v\d+([-.]\d+)*|rev[a-z0-9-]*|final|draft|approved|signed|copy|of|scan|shopcopy|printout|old|new|"
    r"page\d*|(19|20)\d{2}([-_]\d{2}){0,2}|" + MONTHS + r")\b", re.I)


def _norm_stem(name: str) -> str:
    stem = PurePosixPath(name).stem
    stem = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", stem)          # camelCase -> words
    stem = re.sub(r"[_\-.()]+", " ", stem)
    stem = re.sub(r"(" + MONTHS + r")(?=\d{4}\b)", r"\1 ", stem, flags=re.I)  # Nov2026 -> Nov 2026
    stem = NOISE.sub(" ", stem)
    return re.sub(r"[^a-z0-9]", "", stem.lower())


def _status(text: str, strict: bool) -> str | None:
    if re.search(r"\bdraft\b|not approved", text, re.I):
        return "DRAFT"
    words = r"\bfinal\b" if strict else r"\bfinal\b|\bapproved\b|\bsigned\b|\bissued\b"
    if re.search(words, text, re.I):
        return "FINAL"
    return None


def parse_version(name: str, header: str = "") -> dict:
    """Sortable version + status labels from the filename and from the document's own header.

    The two status labels are kept apart so a contradiction (name says FINAL, document
    says DRAFT) can be reported instead of silently picking one.
    """
    stem = PurePosixPath(name).stem
    src = f"{stem} {header}"
    v = None
    m = re.search(r"\bv(\d+)[-._](\d+)\b", src, re.I) or re.search(r"[_ -]v(\d+)()\b", src, re.I)
    if m:
        v = {"label": f"v{m.group(1)}" + (f".{m.group(2)}" if m.group(2) else ""),
             "key": (float(m.group(1)), float(m.group(2) or 0))}
    if v is None:
        m = re.search(r"(?i:rev)[_ -]?([A-Z])\b", src) or re.search(r"(?i:rev)[_ -]?([a-z])\b", src)
        if m:
            v = {"label": f"Rev{m.group(1).upper()}", "key": (float(ord(m.group(1).upper()) - 64), 0.0)}
    if v is None:
        m = re.search(r"rev[_ -]?((19|20)\d{2})(?:-(\d{2}))?", src, re.I)
        if m:
            v = {"label": m.group(0), "key": (float(m.group(1)), float(m.group(3) or 0))}
    if v is None:
        m = re.search(r"rev[_ -]?(\d+)\b", src, re.I)
        if m:
            v = {"label": f"Rev{m.group(1)}", "key": (float(m.group(1)), 0.0)}
    name_status = _status(stem.replace("_", " "), strict=False)
    doc_status = _status(header, strict=True)
    year = None
    ys = re.findall(r"(?<![0-9])((?:19|20)\d{2})(?![0-9])", stem)
    if ys:
        year = int(max(ys))
    return {"version": v["label"] if v else None, "version_key": v["key"] if v else None,
            "status_label": doc_status or name_status, "status_in_name": name_status,
            "status_in_document": doc_status, "name_year": year}


def doc_number(name: str, head_text: str = "") -> str | None:
    for src in (PurePosixPath(name).stem.replace("_", " "), head_text):
        m = DRAWING_RX.search(src)
        if m:
            return m.group(1)
        m = SERIES_RX.search(src)
        if m:
            return f"{m.group(1)}-{int(m.group(2)):02d}" if m.group(1) != "QM" else f"QM-{int(m.group(2)):03d}"
    return None


class _UF:
    def __init__(self):
        self.p = {}

    def find(self, x):
        self.p.setdefault(x, x)
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        self.p[self.find(a)] = self.find(b)


def _shingles(text: str, k: int = 5) -> set:
    w = re.findall(r"[a-z0-9]+", text.lower())
    return {" ".join(w[i:i + k]) for i in range(max(0, len(w) - k + 1))}


def _q(text: str, n: int = 160) -> str:
    t = re.sub(r"\s+", " ", text).strip()
    t = re.sub(r"^\S*\s", "", t, count=1) if t and not t[0].isupper() else t   # drop a cut-off first word
    return t if len(t) <= n else t[: n - 1] + "…"


def build(inventory: list[dict], clean_text: dict[str, str], head_text: dict[str, str]) -> dict:
    """inventory: entries from ingest; clean_text/head_text keyed by path."""
    by_path = {e["path"]: e for e in inventory}
    readable = [e for e in inventory if not e["status"].startswith("skipped")]
    findings = []

    def finding(kind, severity, title, files, detail):
        findings.append({"id": f"DC-{len(findings) + 1:03d}", "type": kind, "severity_hint": severity,
                         "title": title, "files": files, "detail": detail, "status": "proposed",
                         "verified": False})

    # ---------- status in the file name contradicts the document itself
    for e in readable:
        ns, ds = e.get("status_in_name"), e.get("status_in_document")
        if ns and ds and ns != ds:
            controlled_doc = e["category"] in ("Manual", "Policy", "Procedure")
            finding("status_label_conflict", "major" if controlled_doc else "minor",
                    f"File name says {ns}, document says {ds}: {e['name']}", [e["path"]],
                    f"The file is named '{e['name']}' but its own text reads \"{e.get('status_quote') or _q(e.get('title') or '', 120)}\". "
                    "Anyone picking the file by name gets the wrong idea of its approval status.")

    # ---------- exact duplicates
    by_hash = defaultdict(list)
    for e in inventory:
        by_hash[e["sha256"]].append(e["path"])
    exact = []
    for h, paths in by_hash.items():
        if len(paths) > 1:
            paths.sort(key=lambda p: (bool(COPY_MARKERS.search(PurePosixPath(p).name)), "99_" in p, len(p)))
            exact.append({"sha256": h, "keep": paths[0], "duplicates": paths[1:]})
            finding("exact_duplicate", "observation", f"Identical copy of {PurePosixPath(paths[0]).name}",
                    paths, "Byte-for-byte identical files in different places. Keep one controlled copy; "
                           "remove or mark the others so nobody edits the wrong one.")

    # ---------- version chains (union-find over doc number / normalised name / title)
    # A title is only used to link files if it never maps to two different doc numbers.
    def tkey(e):
        return re.sub(r"[^a-z]", "", SERIES_RX.sub(" ", e.get("title") or "").lower())
    title_nums = defaultdict(set)
    for e in readable:
        title_nums[tkey(e)].add(e.get("doc_number"))
    ok_title = {t for t, nums in title_nums.items() if len(t) >= 8 and len(nums - {None}) <= 1}
    uf = _UF()
    for e in readable:
        p = e["path"]
        uf.find(("file", p))
        num = e.get("doc_number")
        if num:
            uf.union(("file", p), ("num", num))
        stem = _norm_stem(e["name"])
        if num:  # also register the name without its number: "QM-001 Quality Manual" -> "qualitymanual"
            stem_wo = _norm_stem(SERIES_RX.sub(" ", DRAWING_RX.sub(" ", e["name"].replace("_", " "))))
            if len(stem_wo) >= 6:
                uf.union(("file", p), ("stem", stem_wo))
            # titles of numbered docs ("Quality Manual") join unnumbered versions with the same title
            if tkey(e) in ok_title:
                uf.union(("file", p), ("stem", tkey(e)))
        elif len(stem) >= 6:
            uf.union(("file", p), ("stem", stem))
            if e["category"] in ("Manual", "Policy", "Procedure") and tkey(e) in ok_title:
                uf.union(("file", p), ("stem", tkey(e)))
    groups = defaultdict(list)
    for e in readable:
        groups[uf.find(("file", e["path"]))].append(e)

    chains = []
    for members in groups.values():
        if len(members) < 2:
            continue
        hashes = {m["sha256"] for m in members}
        if len(hashes) == 1:
            continue  # pure duplicates are reported above
        def sort_key(m):
            vk = m.get("version_key")
            return (vk is None, tuple(vk) if vk else (0, 0), m.get("name_year") or 0, m.get("created") or "")
        has_versions = sum(1 for m in members if m.get("version_key")) >= 2
        ordered = sorted(members, key=sort_key) if has_versions else \
            sorted(members, key=lambda m: (m.get("name_year") or 0, m.get("created") or "", m["name"]))
        latest = ordered[-1]
        chain = {
            "key": latest.get("doc_number") or _norm_stem(latest["name"]),
            "title": latest.get("title") or latest["name"],
            "category": latest["category"],
            "members": [{"path": m["path"], "version": m.get("version"), "status_label": m.get("status_label"),
                         "created": m.get("created"), "name_year": m.get("name_year"),
                         "is_copy": bool(COPY_MARKERS.search(m["name"]))} for m in ordered],
            "latest": latest["path"],
            "flags": [],
        }
        controlled = latest["category"] in ("Manual", "Policy", "Procedure")
        # A "FINAL" that is older than another member = the label lies about currency.
        for i, m in enumerate(ordered[:-1]):
            if "FINAL" in (m.get("status_in_name"), m.get("status_label")):
                later = [x for x in ordered[i + 1:] if not COPY_MARKERS.search(x["name"])]
                if later:
                    msg = (f"'{m['name']}' is labelled FINAL but is superseded by later version(s) "
                           f"{', '.join(x.get('version') or x['name'] for x in later)}"
                           f" ({', '.join((x.get('status_label') or 'no status') for x in later)}).")
                    if all(x.get("status_label") == "DRAFT" for x in later):
                        msg += " The newest version is still a DRAFT, so there is no approved current version."
                    chain["flags"].append(msg)
                    finding("version_conflict", "major" if controlled else "minor",
                            f"'FINAL' {chain['category'].lower()} is older than a later draft",
                            [m["path"]] + [x["path"] for x in later], msg)
        if controlled and latest.get("status_label") == "DRAFT" and not any(f.startswith("'") for f in chain["flags"]):
            msg = f"Latest version '{latest['name']}' is a DRAFT; no approved version of this document is in use."
            chain["flags"].append(msg)
            finding("unapproved_current_version", "minor", f"No approved version of {chain['key']}",
                    [m["path"] for m in ordered], msg)
        copies = [m for m in ordered if COPY_MARKERS.search(m["name"])]
        for c in copies:
            if any(m["sha256"] == c["sha256"] for m in ordered if m is not c):
                continue  # already reported as an exact duplicate
            msg = (f"'{c['name']}' looks like an uncontrolled copy of '{latest['name'] if latest is not c else ordered[0]['name']}'. "
                   "Copies on the shop floor must match the controlled revision or be withdrawn.")
            chain["flags"].append(msg)
            finding("uncontrolled_copy", "observation", f"Uncontrolled copy: {c['name']}",
                    [c["path"]] + [m["path"] for m in ordered if m is not c], msg)
        older = [m for m in ordered[:-1] if not COPY_MARKERS.search(m["name"])]
        if older and latest["category"] in ("Engineering", "Procedure", "Manual", "Policy") and has_versions:
            msg = (f"Superseded revision(s) still in circulation: {', '.join(m['name'] for m in older)}. "
                   f"Current: {latest['name']}. Confirm superseded copies are marked obsolete.")
            chain["flags"].append(msg)
            if latest["category"] == "Engineering":
                finding("superseded_in_circulation", "observation", f"Superseded revision of {chain['key']} in circulation",
                        [m["path"] for m in ordered], msg)
        chains.append(chain)
    chains.sort(key=lambda c: (-len(c["flags"]), c["key"]))

    # ---------- near duplicates by text (only pairs not already in one chain / exact dup)
    chain_of = {m["path"]: ci for ci, c in enumerate(chains) for m in c["members"]}
    sh = {e["path"]: _shingles(clean_text.get(e["path"], "")) for e in readable}
    near = []
    cands = [p for p, s in sh.items() if len(s) >= 30]
    for a, b in combinations(cands, 2):
        if by_path[a]["sha256"] == by_path[b]["sha256"]:
            continue
        sa, sb = sh[a], sh[b]
        if min(len(sa), len(sb)) / max(len(sa), len(sb)) < 0.6:
            continue
        j = len(sa & sb) / len(sa | sb)
        if j >= 0.85:
            same_chain = chain_of.get(a) is not None and chain_of.get(a) == chain_of.get(b)
            near.append({"files": [a, b], "similarity": round(j, 3), "same_version_chain": same_chain})
            if not same_chain:
                finding("near_duplicate", "observation", "Near-identical documents",
                        [a, b], f"Text is {j:.0%} identical. Check which one is current.")

    # ---------- numbering
    present = defaultdict(dict)   # series -> number -> [paths]
    for e in readable:
        num = e.get("doc_number")
        if num and not DRAWING_RX.fullmatch(num):
            s, n = num.split("-")
            present[s].setdefault(int(n), []).append(e["path"])
    referenced = defaultdict(lambda: defaultdict(list))
    for e in readable:
        txt = clean_text.get(e["path"], "")
        for m in SERIES_RX.finditer(txt):
            s, n = m.group(1), int(m.group(2))
            if s not in present:
                continue
            if len(referenced[s][n]) < 3 and e["path"] not in [r["file"] for r in referenced[s][n]]:
                a = max(0, m.start() - 70)
                referenced[s][n].append({"file": e["path"], "quote": _q(txt[a:m.end() + 70])})
    numbering = {}
    for s, nums in present.items():
        missing_ref = {n: refs for n, refs in referenced[s].items() if n not in nums}
        lo, hi = min(nums), max(max(nums), max(missing_ref, default=0))
        gaps = [n for n in range(lo, hi + 1) if n not in nums and n not in missing_ref]
        fmt = (lambda n: f"{s}-{n:03d}") if s == "QM" else (lambda n: f"{s}-{n:02d}")
        numbering[s] = {
            "present": {fmt(n): p for n, p in sorted(nums.items())},
            "referenced_but_missing": {fmt(n): refs for n, refs in sorted(missing_ref.items())},
            "unexplained_gaps": [fmt(n) for n in gaps],
        }
        for n, refs in sorted(missing_ref.items()):
            finding("referenced_document_missing", "minor", f"{fmt(n)} is referenced but not in the data room",
                    [r["file"] for r in refs],
                    f"{len(refs)} document(s) refer to {fmt(n)}, but no such document exists. "
                    f"Example: \"{refs[0]['quote']}\"")
        if gaps:
            finding("numbering_gap", "observation", f"Gaps in {s} numbering: {', '.join(fmt(n) for n in gaps)}",
                    [], "Numbers skipped in the series and never referenced. Fine if deliberate (retired "
                        "numbers); otherwise a procedure may be missing.")

    # ---------- controlled documents without control information
    controlled = []
    for e in readable:
        if e["category"] not in ("Manual", "Policy", "Procedure"):
            continue
        issues = []
        if not e.get("doc_number"):
            issues.append("no document number")
        if not e.get("version"):
            issues.append("no revision/version")
        if e.get("status_label") == "DRAFT":
            issues.append("DRAFT (not approved)")
        controlled.append({"path": e["path"], "doc_number": e.get("doc_number"), "version": e.get("version"),
                           "status_label": e.get("status_label"), "issues": issues})

    skipped = [{"path": e["path"], "status": e["status"], "reason": e.get("skip_reason")}
               for e in inventory if e["status"].startswith("skipped")]
    out_of_scope = [{"path": e["path"], "subtype": e["subtype"], "reason": e.get("skip_reason") or e["subtype"]}
                    for e in inventory if e["category"] == "OutOfScope"]
    return {
        "as_of": config.AS_OF.isoformat(),
        "summary": {
            "files": len(inventory),
            "exact_duplicate_sets": len(exact),
            "version_chains": len(chains),
            "chains_with_flags": sum(1 for c in chains if c["flags"]),
            "near_duplicate_pairs": len(near),
            "controlled_documents": len(controlled),
            "controlled_drafts": sum(1 for c in controlled if "DRAFT (not approved)" in c["issues"]),
            "referenced_but_missing": sum(len(v["referenced_but_missing"]) for v in numbering.values()),
            "skipped": len(skipped),
            "findings": len(findings),
        },
        "findings": findings,
        "exact_duplicates": exact,
        "version_chains": chains,
        "near_duplicates": near,
        "numbering": numbering,
        "controlled_documents": controlled,
        "skipped": skipped,
        "out_of_scope": out_of_scope,
    }
