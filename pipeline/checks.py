"""Floor 2b: test claims against primary evidence and raise findings.

    python -m pipeline.checks

Generic, deterministic rules (dates vs as_of, counts, file-exists, cross-references).
Each finding stores the CLAIM (what a document asserts) and the EVIDENCE (what primary
records show) side by side, with file / location / short quote for both. Claims that
check out are recorded as SUPPORTED too. Everything is "proposed" until a human approves.

Writes out/findings.json and updates the status of claims in out/claims.json.
ISO 9001 clauses are referenced by number and title only.
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import PurePosixPath

from . import config
from .store import Store, ev, to_date

CLAUSES = {
    "4.1": "Understanding the organization and its context", "4.2": "Needs and expectations of interested parties",
    "4.3": "Scope of the QMS", "4.4": "QMS and its processes", "5.1": "Leadership and commitment",
    "5.2": "Quality policy", "5.3": "Roles, responsibilities and authorities",
    "6.1": "Actions to address risks and opportunities", "6.2": "Quality objectives and planning",
    "6.3": "Planning of changes", "7.1": "Resources", "7.1.5": "Monitoring and measuring resources",
    "7.2": "Competence", "7.3": "Awareness", "7.4": "Communication", "7.5": "Documented information",
    "8.1": "Operational planning and control", "8.2": "Requirements for products and services",
    "8.3": "Design and development", "8.4": "Control of externally provided processes, products and services",
    "8.5": "Production and service provision", "8.5.2": "Identification and traceability",
    "8.6": "Release of products and services", "8.7": "Control of nonconforming outputs",
    "9.1": "Monitoring, measurement, analysis and evaluation", "9.1.2": "Customer satisfaction",
    "9.2": "Internal audit", "9.3": "Management review", "10.1": "Improvement",
    "10.2": "Nonconformity and corrective action", "10.3": "Continual improvement",
}
SEV_ORDER = {"major": 0, "minor": 1, "observation": 2}
WORDNUM = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())}

# Our own plain-language list of management-review inputs (not the standard's text).
MR_INPUTS = [
    ("status of actions from previous reviews", r"previous|prior|last review|status of actions"),
    ("changes in internal and external issues", r"change|issue|context"),
    ("customer satisfaction and feedback", r"customer"),
    ("quality objectives", r"objective"),
    ("process performance and product conformity", r"process perf|performance|conformity|on-time|delivery"),
    ("nonconformities and corrective actions", r"nonconform|ncr|corrective"),
    ("monitoring and measurement results", r"monitor|measure|kpi|metric"),
    ("audit results", r"audit"),
    ("supplier performance", r"supplier|provider|vendor"),
    ("adequacy of resources", r"resource"),
    ("effectiveness of actions on risks and opportunities", r"risk|opportunit"),
    ("improvement opportunities", r"improve"),
]


class Results:
    def __init__(self, store: Store):
        self.s = store
        self.findings: list[dict] = []
        self.verified: list[dict] = []          # supported claims, with their evidence
        self.claim_status: dict[str, dict] = {}  # claim id -> {status, finding/verification id}
        self.metrics: dict[str, dict] = {}

    def claim_ref(self, c: dict | None) -> dict | None:
        if not c:
            return None
        return {k: c.get(k) for k in ("id", "subject", "subject_type", "predicate", "value", "source_file", "loc",
                                       "quote", "language", "translation", "confidence")}

    def add(self, check, title, severity, clauses, explanation, against=(), support=(), claim=None,
            verdict="gap", action=None, confidence=0.9, tags=()):
        fid = f"F-{len(self.findings) + 1:03d}"
        claims = claim if isinstance(claim, list) else ([claim] if claim else [])
        self.findings.append({
            "id": fid, "check": check, "title": title, "severity": severity,
            "clauses": [{"id": c, "title": CLAUSES.get(c, "")} for c in clauses],
            "verdict": verdict, "claims": [self.claim_ref(c) for c in claims],
            "evidence_against": list(against), "evidence_for": list(support),
            "explanation": explanation, "recommended_action": action, "confidence": round(confidence, 2),
            "status": "proposed", "verified": False, "tags": list(tags)})
        for c in claims:
            self.claim_status[c["id"]] = {"status": verdict if verdict in ("contradicted", "unverifiable") else "contradicted",
                                          "finding": fid}
        return fid

    def supported(self, check, title, claim, evidence, clauses, explanation):
        vid = f"V-{len(self.verified) + 1:03d}"
        self.verified.append({"id": vid, "check": check, "title": title, "verdict": "supported",
                              "claims": [self.claim_ref(claim)] if claim else [], "evidence_for": evidence,
                              "clauses": [{"id": c, "title": CLAUSES.get(c, "")} for c in clauses],
                              "explanation": explanation, "status": "proposed", "verified": False})
        if claim:
            self.claim_status[claim["id"]] = {"status": "supported", "verification": vid}
        return vid


# ------------------------------------------------------------------ helpers

def claims_where(s: Store, file_rx=None, quote_rx=None, predicate=None, subject=None):
    out = []
    for c in s.claims:
        if file_rx and not re.search(file_rx, c["source_file"], re.I):
            continue
        if quote_rx and not re.search(quote_rx, c["quote"], re.I):
            continue
        if predicate and c["predicate"] != predicate:
            continue
        if subject and str(c["subject"]).upper() != str(subject).upper():
            continue
        out.append(c)
    return out


def days(d1: date, d2: date) -> int:
    return (d1 - d2).days


def numval(text: str) -> int | None:
    t = str(text).strip().lower()
    if t.isdigit():
        return int(t)
    return WORDNUM.get(t)


def person_keys(name: str) -> set[str]:
    """'T. Lindgren' / 'Teresa Lindgren' / 'E. Zielinski' -> {'lindgren', 't lindgren', ...}."""
    n = re.sub(r"\(.*?\)", "", name).replace(".", " ").lower().split()
    if not n:
        return set()
    keys = {n[-1]}
    if len(n) >= 2:
        keys.add(f"{n[0][0]} {n[-1]}")
    return keys


# ------------------------------------------------------------------ 7.1.5 calibration

def check_calibration(r: Results):
    s = r.s
    overdue, never, all_rows = [], [], []
    aliases = {}
    for path, t in s.tables_with(r"^id$|instrument id|gauge id|asset", r"due|next cal", r"instrument|description|gauge"):
        id_h, due_h = s.col(t, r"^id$|instrument id|gauge id|asset"), s.col(t, r"due|next cal")
        last_h, st_h = s.col(t, r"last cal|calibrated"), s.col(t, r"status")
        cert_h, used_h = s.col(t, r"certificate|cert"), s.col(t, r"used for|use")
        name_h, notes_h = s.col(t, r"instrument|description|gauge"), s.col(t, r"notes|remarks")
        days_h = s.col(t, r"days overdue")
        for row in t["rows"]:
            c = row["cells"]
            iid = (c.get(id_h) or "").strip()
            if not re.search(r"\d", iid) or len(iid) > 20:
                continue
            loc = s.row_loc(path, t, row)
            line = " | ".join(f"{k}: {v}" for k, v in c.items())
            rec = {"id": iid, "name": c.get(name_h, ""), "used_for": c.get(used_h, ""), "due": to_date(c.get(due_h)),
                   "last": c.get(last_h, ""), "status": c.get(st_h, ""), "cert": c.get(cert_h, ""),
                   "notes": c.get(notes_h, ""), "file": path, "loc": loc, "line": line,
                   "register_days": c.get(days_h)}
            all_rows.append(rec)
            # aliases: TC-01 / EQ-15 / "CMM" in the instrument name or use, so mentions can be linked
            for a in re.findall(r"\b(?:TC-\d{2}|EQ-\d{2}|CMM)\b", rec["name"] + " " + rec["used_for"]):
                aliases.setdefault(a, []).append(iid)
            if re.search(r"no cal", rec["status"] + rec["notes"], re.I):
                continue
            if re.search(r"never|not calibrated", f"{rec['last']} {rec['status']}", re.I):
                never.append(rec)
            elif rec["due"] and rec["due"] < s.as_of:
                rec["days_overdue"] = days(s.as_of, rec["due"])
                overdue.append(rec)
                if re.search(r"\bok\b|current|valid", rec["status"], re.I):
                    r.add("calibration", f"{iid} marked '{rec['status']}' but its due date has passed", "major",
                          ["7.1.5"], f"Due {rec['due']}, which is {rec['days_overdue']} days before {s.as_of}.",
                          against=[ev(path, loc, line, "register row")], verdict="contradicted")
    r.metrics["calibration"] = {"rows": all_rows, "overdue": overdue, "never": never, "aliases": aliases}
    r.metrics["instruments_overdue"] = {"count": len(overdue), "ids": [o["id"] for o in overdue],
                                        "evidence": [ev(o["file"], o["loc"], o["line"], "register row") for o in overdue]}
    if overdue:
        worst = max(overdue, key=lambda o: o["days_overdue"])
        r.add("calibration", f"{len(overdue)} measuring instruments are past their calibration due date", "major",
              ["7.1.5"],
              f"As of {s.as_of}: {', '.join(f'{o['id']} ({o['days_overdue']} d)' for o in overdue)}. "
              f"Longest overdue: {worst['id']} {worst['name']} ({worst['days_overdue']} days). Results measured with "
              "these instruments since their due dates cannot be shown to be valid.",
              against=[ev(o["file"], o["loc"], o["line"], "register row") for o in overdue],
              action="Calibrate or withdraw each instrument; assess product measured since the due date (see blast radius).")

    # instruments used on product while overdue / never calibrated
    for rec in overdue + never:
        ids = [rec["id"]] + [a for a, v in aliases.items() if rec["id"] in v]
        uses = []
        for p, d in s.docs.items():
            if p == rec["file"] or s.by_path[p]["category"] in ("Certificate",):
                continue
            for seg in d["segments"]:
                if any(re.search(rf"\b{re.escape(i)}\b", seg["text"]) for i in ids):
                    # a USE is an inspection record, routing, process log or traveller - not a memo
                    # or investigation note that merely mentions the instrument
                    sub = s.by_path[p].get("subtype") or ""
                    if s.by_path[p]["category"] in ("Record", "Engineering", "Report", "Log") and \
                            not re.search(r"memo|letter|notes|bulletin|NCR|CAR|complaint|management|supplier", sub, re.I) and \
                            not re.search(r"calibration register", seg["text"], re.I):
                        uses.append((p, seg))
                        break
        rec["uses"] = [{"file": p, "loc": seg["loc"], "quote": seg["text"][:200], "date": str(s.doc_date(p) or "")}
                       for p, seg in uses]
        if not uses:
            continue
        after = [u for u in rec["uses"] if u["date"] and rec.get("due") and u["date"] > str(rec["due"])]
        if rec in never:
            r.add("calibration", f"{rec['id']} ({rec['name']}) has never been calibrated but is used to accept product",
                  "major", ["7.1.5", "8.6"],
                  f"Register: last calibration '{rec['last']}', notes '{rec['notes']}'. It appears in "
                  f"{len(uses)} record(s) of product inspection or routing, so those results are not traceable "
                  "to a calibrated standard.",
                  against=[ev(rec["file"], rec["loc"], rec["line"], "register row")] +
                          [ev(u["file"], u["loc"], u["quote"], "used in") for u in rec["uses"]],
                  action="Calibrate before further use; re-verify the first articles measured on it.")
        elif after:
            r.add("calibration", f"{rec['id']} ({rec['name']}) used on product after its due date {rec['due']}",
                  "major", ["7.1.5", "8.6"],
                  f"{len(after)} record(s) dated after the due date reference it.",
                  against=[ev(rec["file"], rec["loc"], rec["line"], "register row")] +
                          [ev(u["file"], u["loc"], u["quote"], f"used {u['date']}") for u in after],
                  action="Assess and, if needed, recall product checked with this instrument since the due date.")

    # "certificate on file" claims vs certificate files that actually exist
    cert_docs = [e for e in s.inventory if e["category"] == "Certificate" and e["path"] in s.docs]
    for rec in all_rows:
        if not re.search(r"on file", rec["cert"], re.I):
            continue
        claim = next(iter(claims_where(s, file_rx=re.escape(rec["file"]), subject=rec["id"], quote_rx="on file")), None)
        found = [e for e in cert_docs if rec["id"] in e["name"] or rec["id"] in s.text(e["path"])]
        if found:
            r.supported("calibration", f"Calibration certificate for {rec['id']} exists", claim,
                        [ev(e["path"], "p.1", f"{e['name']}: {s.text(e['path'])[:150]}", "certificate") for e in found],
                        ["7.1.5"], "The register's 'on file' entry matches a certificate in the data room.")
        else:
            r.add("calibration", f"Register says a certificate is on file for {rec['id']}, but none exists", "major",
                  ["7.1.5", "7.5"],
                  f"Searched {len(cert_docs)} certificate files: none mention {rec['id']}. The register entry "
                  f"'{rec['cert']}' cannot be backed by a record.",
                  claim=claim, verdict="contradicted",
                  against=[ev("(data room)", "all certificate files",
                              f"No certificate mentions {rec['id']}. Certificates present: "
                              + ", ".join(e["name"] for e in cert_docs if re.search(r"cal", e['subtype'] or "", re.I)), "search")],
                  action="Obtain the certificate from the calibration lab or correct the register.")


# ------------------------------------------------------------------ 10.2 containment / CAR records

def check_containment(r: Results):
    s = r.s
    cal = r.metrics.get("calibration", {"overdue": [], "never": []})
    bad = {o["id"]: o for o in cal["overdue"] + cal["never"]}
    for c in claims_where(s, predicate="quarantined"):
        e = s.by_path[c["source_file"]]
        if e["category"] != "Record" or not re.search(r"equipment|instrument|gauge|measur|tool", c["quote"], re.I):
            continue
        cdate = s.doc_date(c["source_file"])
        against, registers = [], []
        for o in bad.values():
            used_after = [u for u in o.get("uses", []) if cdate and u["date"] and u["date"] > str(cdate)]
            for u in used_after:
                against.append(ev(u["file"], u["loc"], u["quote"], f"{o['id']} used on product {u['date']}, after the claim"))
            if used_after:
                registers.append(ev(o["file"], o["loc"], o["line"], "register still shows it overdue, not withdrawn"))
        # NCRs after the claim on parts whose routing uses an overdue instrument
        routed = defaultdict(set)
        for p, t in s.tables_with(r"^op$|operation", r"equipment|gauge"):
            eq_h = s.col(t, r"equipment|gauge")
            for row in t["rows"]:
                if (row["cells"].get(eq_h) or "") in bad:
                    routed[t["name"]].add(row["cells"][eq_h])
                    against.append(ev(p, s.row_loc(p, t, row), " | ".join(f"{k}: {v}" for k, v in row["cells"].items()),
                                      f"routing for {t['name']} requires {row['cells'][eq_h]}"))
        for p, t in s.tables_with(r"ncr", r"opened", r"description"):
            for row in t["rows"]:
                cc = row["cells"]
                od = to_date(cc.get(s.col(t, "opened")))
                part = cc.get(s.col(t, r"part"), "")
                if cdate and od and od > cdate and any(pt in part for pt in routed):
                    against.append(ev(p, s.row_loc(p, t, row), " | ".join(f"{k}: {v}" for k, v in cc.items()),
                                      f"NCR {od} on {part}, a part checked with an overdue instrument"))
        photos = [x for x in s.inventory if x["ext"] in (".jpg", ".jpeg", ".png") and re.search(r"overdue|expired", x["name"], re.I)
                  and re.search(r"calibrat", x["path"], re.I)]
        for x in photos:
            against.append(ev(x["path"], "photo", f"Photo filed under calibration records named '{x['name']}' "
                              f"(taken {x.get('exif_datetime', '?')}). No legible text: a person must confirm what it shows.",
                              "photo (filename only, weak)", conf=0.4))
        if against:
            # strongest first: use on product after the claim, later NCRs, photos, then register rows
            against = against + registers
            r.add("containment", "Containment claim 'quarantined measuring equipment' is contradicted by later records",
                  "major", ["10.2", "7.1.5"],
                  f"{PurePosixPath(c['source_file']).name} (dated {cdate}) states the affected equipment was quarantined. "
                  "The calibration register still lists the instruments as overdue (not withdrawn), and records after "
                  "that date show them still in use on product.",
                  claim=c, verdict="contradicted", against=against[:20],
                  action="Physically quarantine and tag the instruments; record the containment with dates and names.")


def check_corrective_actions(r: Results):
    s = r.s
    for e in s.entries("Record", subtype_rx=r"NCR|CAR|complaint"):
        fields = [f for f in s.facts if f["kind"] == "field" and f["source_file"] == e["path"]]
        blanks = [f for f in fields if f["blank"] and re.search(r"root cause|corrective action|verification|conclusion|disposition", f["label"], re.I)]
        # also prose "Conclusion:" followed by "to be continued"
        tbc = [sg for sg in s.segments(e["path"]) if re.search(r"to be continued|tbd|tba|pending", sg["text"], re.I)]
        due = next((to_date(f["value"]) for f in fields if re.search(r"due", f["label"], re.I) and to_date(f["value"])), None)
        ids = [i for t, i in s.ents(e["name"].replace("_", " ")) if t in ("car", "ncr", "complaint")]
        title_id = ids[0] if ids else e["name"]
        if blanks or tbc:
            sev = "major" if re.search(r"CAR|complaint|CC-", e["name"]) else "minor"
            r.add("corrective_action", f"{title_id}: root cause / corrective action not recorded", sev, ["10.2"],
                  "Required sections are blank or marked unfinished, so there is no evidence the cause was found "
                  "or the problem fixed." + (f" Due date was {due} ({days(s.as_of, due)} days ago)." if due and due < s.as_of else ""),
                  against=[ev(e["path"], f["loc"], f["quote"], "blank field") for f in blanks] +
                          [ev(e["path"], sg["loc"], sg["text"], "unfinished") for sg in tbc[:2]],
                  action="Complete the investigation (e.g. 5-why / 8D), record cause, action and effectiveness check.")
        if due and due < s.as_of and re.search(r"CAR", e["name"]):
            mails = [m for m in s.mentions("car", title_id) if s.by_path[m["source_file"]]["category"] == "Email"]
            r.add("corrective_action", f"{title_id} is {days(s.as_of, due)} days past its due date {due}", "major",
                  ["10.2", "9.1.2"],
                  "The corrective action response was due to the customer and no closure record exists.",
                  against=[ev(e["path"], f["loc"], f["quote"], "due date") for f in fields if re.search(r"due", f["label"], re.I)] +
                          [ev(m["source_file"], m["loc"], m["quote"], "customer follow-up") for m in mails[:3]])

    # promises made in email ("8D within 30 days") with no fulfilling record
    for e in s.entries("Email"):
        segs = s.segments(e["path"])
        for sg in segs:
            m = re.search(r"\b(8D|corrective action)\b[^.]{0,40}\bwithin (\d{1,3}) days", sg["text"], re.I)
            if not m:
                continue
            d0 = s.doc_date(e["path"])
            deadline = d0 + timedelta(days=int(m[2])) if d0 else None
            cid = next((i for t, i in s.ents(" ".join(x["text"] for x in segs)) if t == "complaint"), None)
            done = [x for x in s.inventory if re.search(r"\b8D\b", x["name"]) or
                    (x["category"] != "Email" and x["path"] in s.docs and re.search(r"\b8D\b.{0,80}(root cause|D4|D5|permanent)", s.text(x["path"]), re.I))]
            if deadline and deadline < s.as_of and not done:
                commit = next((x for x in segs if re.search(r"will (begin|start|initiate|send|provide).{0,40}(8D|corrective)", x["text"], re.I)), None)
                r.add("corrective_action", f"8D / corrective action requested for {cid or 'customer complaint'} by {deadline} was never produced",
                      "major", ["10.2", "9.1.2", "8.7"],
                      f"The customer asked for it within {m[2]} days of {d0}; no 8D or corrective-action report exists in "
                      f"the data room as of {s.as_of}.",
                      claim=next(iter(claims_where(s, file_rx=re.escape(e["path"]), quote_rx=r"8D")), None),
                      verdict="contradicted",
                      against=[ev(e["path"], sg["loc"], sg["text"], "request")] +
                              ([ev(e["path"], commit["loc"], commit["text"], "commitment")] if commit else []) +
                              [ev("(data room)", "search", "No document named or containing an 8D report was found.", "search")])
            break


# ------------------------------------------------------------------ 8.7 NCR log

def check_ncr_log(r: Results):
    s = r.s
    for path, t in s.tables_with(r"ncr", r"opened", r"status"):
        id_h, op_h, st_h = s.col(t, r"ncr"), s.col(t, r"opened"), s.col(t, r"status")
        disp_h, desc_h, dopen_h = s.col(t, r"disposition"), s.col(t, r"description"), s.col(t, r"days open")
        for row in t["rows"]:
            c = row["cells"]
            if not re.search(r"open", c.get(st_h, ""), re.I):
                continue
            od = to_date(c.get(op_h))
            if not od:
                continue
            age = days(s.as_of, od)
            nid = c.get(id_h)
            line = " | ".join(f"{k}: {v}" for k, v in c.items())
            against = [ev(path, s.row_loc(path, t, row), line, "NCR log")]
            # the NCR record itself (scan / form), if it exists
            recs = [m for m in s.mentions("ncr", nid) if m["source_file"] != path]
            against += [ev(m["source_file"], m["loc"], m["quote"], "related record") for m in recs[:3]]
            if age > 60:
                use_as_is = re.search(r"use as is", c.get(disp_h, ""), re.I)
                r.add("ncr", f"{nid} open for {age} days" + (" with a 'use as is' disposition" if use_as_is else ""),
                      "major" if (age > 180 or use_as_is) else "minor", ["8.7", "10.2"],
                      f"Opened {od}; still open on {s.as_of}." +
                      (" 'Use as is' needs a documented justification and, where required, customer concession."
                       if use_as_is else "") +
                      (f" Register says {c.get(dopen_h)} days (computed on an earlier date)." if c.get(dopen_h) and
                       abs(int(re.sub(r'\D', '', c.get(dopen_h)) or 0) - age) > 3 else ""),
                      against=against, action="Decide and record disposition, cause and closure; get concession if needed.")


# ------------------------------------------------------------------ 8.4 suppliers

def _cert_expiry(s: Store, path: str):
    best, seg_best = None, None
    for sg in s.segments(path):
        if re.search(r"expir|valid to|valid until|hasta|vigencia|\bau\b.{0,15}20\d\d|until", sg["text"], re.I):
            for d in re.findall(r"20\d{2}-\d{2}-\d{2}", sg["text"]):
                dd = date.fromisoformat(d)
                if not best or dd > best:
                    best, seg_best = dd, sg
    return best, seg_best


def _cert_scope(s: Store, path: str):
    """Text after 'Scope' / 'Portée' / 'Alcance' on its line, plus short continuation lines."""
    for sg in s.segments(path):
        lines = sg["text"].splitlines()
        for i, ln in enumerate(lines):
            m = re.search(r"\b(scope|portée|alcance)\b(?:\s+(?:of|de la)\s+\w+)?(?:\s*/\s*\w+)?\s*[:|]?\s*(.*)", ln, re.I)
            if not m:
                continue
            parts = [m[2].strip()] if m[2].strip() else []
            for nxt in lines[i + 1:i + 4]:
                if re.search(r"[:|]|certif|registration|registro", nxt, re.I) or len(nxt) > 90:
                    break
                parts.append(nxt.strip())
            scope = re.sub(r"^(registration|certification)\s+", "", " ".join(p for p in parts if p), flags=re.I).strip(" .|")
            if len(scope) > 8:
                return scope, sg
    return None, None


def check_suppliers(r: Results):
    s = r.s
    asl_names = set()
    for path, t in s.tables_with(r"^supplier$|supplier name|vendor", r"iso|cert", r"status|approv"):
        sup_h, iso_h = s.col(t, r"^supplier$|supplier name|vendor"), s.col(t, r"iso.*status|iso 9001")
        no_h, exp_h = s.col(t, r"cert no|certificate no"), s.col(t, r"cert expiry|expiry")
        com_h, nxt_h = s.col(t, r"commodity|scope|product"), s.col(t, r"next review|re-?eval")
        for row in t["rows"]:
            c = row["cells"]
            sup = (c.get(sup_h) or "").strip()
            if not sup or len(sup) > 70:
                continue
            asl_names.add(sup)
            key = next((k for k, (typ, canon) in s.names.items() if canon == sup), sup.split()[0].lower())
            loc, line = s.row_loc(path, t, row), " | ".join(f"{k}: {v}" for k, v in c.items())
            row_ev = ev(path, loc, line, "approved supplier list")
            iso = c.get(iso_h, "")
            claim = next(iter(claims_where(s, file_rx=re.escape(path), subject=sup, predicate=iso_h)), None) if iso_h else None
            certs = [e for e in s.entries("Certificate", subtype_rx=r"ISO") if key in e["name"].lower() or
                     (c.get(no_h) and c[no_h] in s.text(e["path"]))]
            if re.search(r"valid", iso, re.I):
                if not certs:
                    r.add("suppliers", f"{sup}: ASL says ISO 9001 valid, but no certificate is on file", "minor", ["8.4"],
                          "No certificate document for this supplier was found.", claim=claim, verdict="unverifiable",
                          against=[row_ev])
                for ce in certs:
                    exp, seg = _cert_expiry(s, ce["path"])
                    cert_ev = ev(ce["path"], seg["loc"] if seg else "p.1", seg["text"] if seg else ce["name"],
                                 "supplier certificate", conf=(ce.get("ocr") or {}).get("mean_conf", 0.95))
                    if ce.get("language") == "fr":
                        from .extract import fr_gloss
                        cert_ev["translation"] = fr_gloss(cert_ev["quote"])
                    if exp and exp < s.as_of:
                        extra = []
                        for p2, sg2 in s.find_segments(r"renouvel|renewal|report|postpon|delay"):
                            if key in s.text(p2).lower() and s.by_path[p2]["category"] != "Certificate" and re.search(r"renouvel|renewal", sg2["text"], re.I):
                                extra.append(ev(p2, sg2["loc"], sg2["text"], "renewal correspondence"))
                                break
                        r.add("suppliers", f"{sup}: ASL says 'ISO 9001 - valid' but the certificate expired {exp}", "major",
                              ["8.4"],
                              f"Certificate expiry {exp} is {days(s.as_of, exp)} days before {s.as_of}. "
                              + ("The ASL leaves the expiry date blank, so the lapse went unnoticed." if not c.get(exp_h) else
                                 f"The ASL lists expiry {c.get(exp_h)}."),
                              claim=claim, verdict="contradicted", support=[], against=[cert_ev, row_ev] + extra,
                              action="Request the renewed certificate or re-evaluate the supplier; update the ASL.")
                    elif exp:
                        if exp - s.as_of <= timedelta(days=60):
                            r.add("suppliers", f"{sup}: ISO 9001 certificate expires {exp} ({(exp - s.as_of).days} days)",
                                  "observation", ["8.4"], "Valid today but expiring soon; request the renewal now.",
                                  against=[cert_ev, row_ev])
                        r.supported("suppliers", f"{sup}: ISO 9001 certificate valid until {exp}", claim, [cert_ev],
                                    ["8.4"], f"Certificate valid on {s.as_of}.")
                    # scope vs what is bought
                    scope, sseg = _cert_scope(s, ce["path"])
                    # Only compare scopes written in English; another language needs a human reading.
                    if scope and c.get(com_h) and ce.get("language") in ("en", "mixed", None):
                        stems = {w[:5] for w in re.findall(r"[a-z]{4,}", scope.lower())}
                        uncovered = []
                        for term in re.split(r",|;|/|\band\b", c[com_h]):
                            words = [w[:5] for w in re.findall(r"[a-z]{4,}", term.lower())]
                            if words and not any(w in stems for w in words):
                                uncovered.append(term.strip())
                        if uncovered:
                            buys = []
                            for p, t2 in s.tables_with(r"supplier", r"description"):
                                sh, dh = s.col(t2, r"^supplier$"), s.col(t2, r"description")
                                for row2 in t2["rows"]:
                                    if row2["cells"].get(sh) == sup and any(
                                            any(w in (row2["cells"].get(dh) or "").lower() for w in re.findall(r"[a-z]{4,}", u.lower()))
                                            for u in uncovered):
                                        buys.append(ev(p, s.row_loc(p, t2, row2), " | ".join(f"{k}: {v}" for k, v in row2["cells"].items()), "purchase"))
                            r.add("suppliers", f"{sup}: certificate scope does not cover {', '.join(uncovered)}", "minor",
                                  ["8.4"], f"Certificate scope: '{scope}'. The ASL approves them for '{c[com_h]}'.",
                                  against=[ev(ce["path"], sseg["loc"], sseg["text"], "certificate scope"), row_ev] + buys[:3],
                                  action="Evaluate these items separately (e.g. receiving inspection, CoC) or get a scope statement.")
            nxt = to_date(c.get(nxt_h)) if nxt_h else None
            if nxt and nxt < s.as_of:
                r.add("suppliers", f"{sup}: supplier re-evaluation was due {c.get(nxt_h)}", "minor", ["8.4"],
                      "The scheduled re-evaluation date has passed.", against=[row_ev])

    # evaluation records with a re-evaluation date that has passed
    for e in s.entries("Record", subtype_rx=r"supplier evaluation"):
        for f in [f for f in s.facts if f["kind"] == "field" and f["source_file"] == e["path"]]:
            if re.search(r"re-?eval|next (eval|review)", f["label"], re.I) and f["dates"]:
                d = date.fromisoformat(f["dates"][0]["date"])
                if d < s.as_of:
                    r.add("suppliers", f"Supplier re-evaluation due {d} has passed ({e['name']})", "minor", ["8.4"],
                          f"Due {days(s.as_of, d)} days ago.", against=[ev(e["path"], f["loc"], f["quote"], "evaluation record")])

    # suppliers bought from but not on the ASL (with spend)
    if not asl_names:
        return
    asl_keys = {n.split()[0].lower() for n in asl_names}
    code_to_name = {}
    for p, t in s.tables_with(r"vendor_?(id|code)|^code$", r"vendor_?name|^supplier$"):
        ch, nh = s.col(t, r"vendor_?(id|code)|^code$"), s.col(t, r"vendor_?name|^supplier$")
        for row in t["rows"]:
            if row["cells"].get(ch) and row["cells"].get(nh):
                code_to_name[row["cells"][ch]] = row["cells"][nh]
    spend = defaultdict(lambda: {"po": Counter(), "ap": Counter(), "po_ev": [], "ap_ev": []})
    for p, t in s.tables_with(r"^po no|^po$|po number", r"^supplier$", r"amount|total"):
        sh, ah, cur = s.col(t, r"^supplier$"), s.col(t, r"line amount|amount"), s.col(t, r"^cur")
        for row in t["rows"]:
            sup = row["cells"].get(sh)
            if sup and sup.split()[0].lower() not in asl_keys:
                try:
                    spend[sup]["po"][row["cells"].get(cur, "")] += float(row["cells"].get(ah) or 0)
                except ValueError:
                    pass
                spend[sup]["po_ev"].append(ev(p, s.row_loc(p, t, row), " | ".join(f"{k}: {v}" for k, v in row["cells"].items()), "purchase order"))
    for p, t in s.tables_with(r"^vendor$", r"invoice", r"total"):
        vh, th = s.col(t, r"^vendor$"), s.col(t, r"total cad|^total$")
        for row in t["rows"]:
            code = row["cells"].get(vh)
            sup = code_to_name.get(code, code)
            if sup and sup.split()[0].lower() not in asl_keys:
                try:
                    spend[sup]["ap"]["CAD"] += float(row["cells"].get(th) or 0)
                except ValueError:
                    pass
                spend[sup]["ap_ev"].append(ev(p, s.row_loc(p, t, row), " | ".join(f"{k}: {v}" for k, v in row["cells"].items()), "AP invoice"))
    for sup, v in spend.items():
        if not v["po_ev"]:
            continue  # non-product vendors (freight, insurance) only appear in AP
        po_txt = ", ".join(f"{cur} {amt:,.0f}" for cur, amt in v["po"].items())
        ap_txt = ", ".join(f"{cur} {amt:,.0f}" for cur, amt in v["ap"].items()) or "none"
        rule = next(iter(s.find_segments(r"only suppliers on this list|approved supplier", [p for p, _ in s.tables_with(r"^supplier$", r"iso")])), None)
        r.add("suppliers", f"{sup} is bought from but is not on the approved supplier list", "major", ["8.4"],
              f"{len(v['po_ev'])} PO line(s) totalling {po_txt}; AP invoices {ap_txt}. No evaluation or approval record.",
              against=v["po_ev"][:4] + v["ap_ev"][:2] + ([ev(rule[0], rule[1]["loc"], rule[1]["text"], "own rule")] if rule else []),
              action="Evaluate and approve (or stop buying); review product already received from this supplier.")


# ------------------------------------------------------------------ 9.3 management review

def check_management_review(r: Results):
    s = r.s
    mr_docs = [e for e in s.inventory if e["path"] in s.docs and
               re.search(r"management[ _-]review|mgmt[ _-]review|(^|[/_ ])mr[_ ]", e["path"] + " " + (e.get("title") or ""), re.I)]
    minutes = [e for e in mr_docs if re.search(r"minutes|decisions|actions agreed", s.text(e["path"]), re.I)
               and not re.search(r"agenda", e["name"], re.I)]
    against, support = [], []
    for e in mr_docs:
        if e["category"] == "Calendar":
            atts = [sg for sg in s.segments(e["path"]) if sg["text"].startswith("Attendee:")]
            pending = [a for a in atts if "NEEDS-ACTION" in a["text"]]
            if atts and len(pending) == len(atts):
                against.append(ev(e["path"], pending[0]["loc"],
                                  f"Calendar invite only: all {len(atts)} attendees still 'NEEDS-ACTION' (never accepted). "
                                  + "; ".join(a["text"] for a in atts), "invite"))
        elif re.search(r"agenda", e["name"] + (e.get("title") or ""), re.I):
            text = s.text(e["path"]).lower()
            missing = [name for name, rx in MR_INPUTS if not re.search(rx, text)]
            if missing:
                against.append(ev(e["path"], "agenda items", f"Agenda does not cover: {', '.join(missing)}", "agenda"))
    for c in claims_where(s, quote_rx=r"management review|nobody took minutes|minutes"):
        if re.search(r"no minutes|nobody took minutes|not recorded", c["quote"], re.I):
            support.append(ev(c["source_file"], c["loc"], c["quote"], "company's own statement"))
    if not minutes:
        r.add("management_review", "No record of a management review (no minutes, decisions or actions)", "major",
              ["9.3", "5.1"],
              f"Found {len(mr_docs)} management-review document(s), but none record what was reviewed or decided. "
              "Without minutes the review cannot be shown to have happened.",
              against=against + [ev("(data room)", "search", "No minutes or decision record for a management review.", "search")],
              support=support,
              action="Hold the review with all required inputs; record attendees, decisions and actions.")


# ------------------------------------------------------------------ 7.2 / 7.3 training

def check_training(r: Results):
    s = r.s
    for path, t in s.tables_with(r"^name$|employee", r"awareness|orientation|ticket"):
        name_h = s.col(t, r"^name$|employee")
        aw_h, or_h = s.col(t, r"awareness"), s.col(t, r"orientation")
        tk_h, st_h, notes_h = s.col(t, r"ticket|qualif"), s.col(t, r"start"), s.col(t, r"notes")
        people = [row for row in t["rows"] if row["cells"].get(name_h) and len(row["cells"][name_h]) < 50]
        if aw_h:
            done = [row for row in people if to_date(row["cells"].get(aw_h))]
            r.metrics["awareness"] = {"done": len(done), "total": len(people), "file": path,
                                      "evidence": ev(path, f"sheet '{t['name']}' column '{aw_h}'",
                                                     f"{len(done)} of {len(people)} people have an ISO awareness date", "computed")}
        lapsed, expiring = [], []
        for row in people:
            c = row["cells"]
            loc, line = s.row_loc(path, t, row), " | ".join(f"{k}: {v}" for k, v in c.items())
            val = c.get(tk_h, "") if tk_h else ""
            exp = to_date(val)
            if val and (re.search(r"lapsed|expired", val, re.I) or (exp and exp < s.as_of)):
                lapsed.append((row, loc, line, val))
            elif exp and exp - s.as_of <= timedelta(days=60):
                expiring.append((row, loc, line, val))
            start = to_date(c.get(st_h)) if st_h else None
            if start and or_h and not c.get(or_h) and days(s.as_of, start) < 365:
                r.add("training", f"{c[name_h]} (started {start}) has no orientation record", "minor", ["7.2", "7.3"],
                      "New starter with no recorded orientation.", against=[ev(path, loc, line, "training matrix")])
            note = c.get(notes_h, "") if notes_h else ""
            for h in t.get("headers") or []:
                if h and len(h) >= 3 and h.lower() in note.lower() and not c.get(h) and h != notes_h:
                    r.add("training", f"{c[name_h]} works on '{h}' with no training recorded", "minor", ["7.2"],
                          f"Note says '{note}' but the '{h}' column is blank.", against=[ev(path, loc, line, "training matrix")])
        r.metrics["tickets_lapsed"] = {"count": len(lapsed), "names": [x[0]["cells"][name_h] for x in lapsed],
                                       "evidence": [ev(path, x[1], x[2], "training matrix") for x in lapsed]}
        for row, loc, line, val in lapsed:
            who = row["cells"][name_h]
            work = [(p, sg) for p, sg in s.find_segments(r"welder|weld") if any(k in sg["text"].lower() for k in person_keys(who))
                    and s.by_path[p]["category"] in ("Engineering", "Record") and p != path]
            r.add("training", f"{who}: welding qualification lapsed ({val})" + (" but still assigned welding work" if work else ""),
                  "major" if work else "minor", ["7.2"],
                  "A lapsed welder qualification means welds made since then are not by a qualified welder.",
                  against=[ev(path, loc, line, "training matrix")] + [ev(p, sg["loc"], sg["text"], "current assignment") for p, sg in work[:2]],
                  action="Re-qualify before further welding; review welds made since the lapse.")
        for row, loc, line, val in expiring:
            r.add("training", f"{row['cells'][name_h]}: qualification expires soon ({val})", "observation", ["7.2"],
                  "Renew before it lapses.", against=[ev(path, loc, line, "training matrix")])


# ------------------------------------------------------------------ 9.2 internal audits

def check_internal_audits(r: Results):
    s = r.s
    for path, t in s.tables_with(r"audit", r"planned", r"auditor"):
        pl_h, st_h, rep_h = s.col(t, r"planned"), s.col(t, r"status"), s.col(t, r"report")
        au_h, ae_h, id_h = s.col(t, r"^auditor"), s.col(t, r"auditee"), s.col(t, r"audit no|^id")
        due = []
        for row in t["rows"]:
            c = row["cells"]
            pd = to_date(c.get(pl_h))
            if pd and pd < s.as_of and not c.get(st_h) and not c.get(rep_h):
                due.append(ev(path, s.row_loc(path, t, row), " | ".join(f"{k}: {v}" for k, v in c.items()), "planned, no status/report"))
            if c.get(au_h) and c.get(ae_h) and person_keys(c[au_h]) & set().union(*[person_keys(x) for x in re.split(r"/|,", c[ae_h])]):
                r.add("internal_audit", f"{c.get(id_h)}: auditor audits their own area", "minor", ["9.2"],
                      "Auditor and auditee are the same person, so the audit is not independent.",
                      against=[ev(path, s.row_loc(path, t, row), " | ".join(f"{k}: {v}" for k, v in c.items()), "audit schedule")])
        r.metrics["audits"] = {"planned_past": len(due), "held": 0}
        if due:
            r.add("internal_audit", f"{len(due)} planned internal audits have no status or report", "major", ["9.2"],
                  f"All of these were planned before {s.as_of}; none show a result or report reference.",
                  against=due, action="Train auditors, run the audits, keep checklists and reports.")


# ------------------------------------------------------------------ 6.2 objectives

def check_objectives(r: Results):
    s = r.s
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    for path, t in s.tables_with(r"objective", r"target", r"^jan$"):
        yr = s.by_path[path].get("name_year") or s.as_of.year
        obj_h, tg_h = s.col(t, r"objective"), s.col(t, r"target")
        for row in t["rows"]:
            c = row["cells"]
            m = re.match(r"\s*(>=|<=|<|>|≥|≤)\s*([\d.]+)\s*%?", c.get(tg_h, ""))
            if not m:
                continue
            op, lim = m[1], float(m[2]) / (100 if "%" in c.get(tg_h, "") else 1)
            vals = [(mo, float(c[mo])) for mo in months if c.get(mo) not in (None, "")]
            fails = [mo for mo, v in vals if not ({">=": v >= lim, "≥": v >= lim, ">": v > lim, "<=": v <= lim,
                                                    "≤": v <= lim, "<": v < lim}[op])]
            loc, line = s.row_loc(path, t, row), " | ".join(f"{k}: {v}" for k, v in c.items())
            if len(fails) >= 3:
                r.add("objectives", f"Objective '{c[obj_h]}' missed in {len(fails)} of {len(vals)} months", "minor",
                      ["6.2", "9.1", "10.2"], f"Target {c[tg_h]}; missed in {', '.join(fails)}. No action record found.",
                      against=[ev(path, loc, line, "objectives register")])
        last = max((i for i, mo in enumerate(months) if any(rw["cells"].get(mo) for rw in t["rows"])), default=None)
        if last is not None and yr < s.as_of.year or (last is not None and last < 11 and yr == s.as_of.year):
            r.add("objectives", f"Quality objectives tracking stops after {months[last]} {yr}", "minor", ["6.2", "9.1"],
                  f"No monitoring data after {months[last]} {yr}" +
                  (f", and no objectives file for {s.as_of.year} exists." if yr < s.as_of.year and not any(
                      str(s.as_of.year) in e["name"] for e in s.entries(subtype_rx="objective")) else "."),
                  against=[ev(path, "header", f"Months with data end at {months[last]}", "objectives register")])


# ------------------------------------------------------------------ customer deadlines in correspondence

def check_deadlines(r: Results):
    s = r.s
    for e in s.entries("Email"):
        for sg in s.segments(e["path"]):
            m = re.search(r"(conditional|suspend|disqualif|probation|remove[d]? from)[^.]{0,80}\bby (\d{1,2} [A-Z][a-z]+|[A-Z][a-z]+ \d{1,2})", sg["text"])
            if not m:
                continue
            d0 = s.doc_date(e["path"])
            dl = to_date(f"{m[2]} {d0.year}") if d0 else None
            if dl and dl < s.as_of:
                status_docs = [ev(c["source_file"], c["loc"], c["quote"], "internal status report")
                               for c in claims_where(s, quote_rx=r"chased|overdue") if "CAR" in c["quote"] or "chased" in c["quote"]][:2]
                audit = [ev(p, sg2["loc"], sg2["text"], "customer audit report") for p, sg2 in s.find_segments(r"conditional approval")][:1]
                r.add("deadlines", f"Customer deadline {dl} has passed: risk of '{m[1]}' status", "major", ["9.1.2", "10.2", "5.1"],
                      f"The customer set {dl} as the last date; it is {days(s.as_of, dl)} days past. Escalate to top management.",
                      against=[ev(e["path"], sg["loc"], sg["text"], "customer email")] + audit + status_docs,
                      action="Escalate now: send the overdue response and confirm the customer's current status.")


# ------------------------------------------------------------------ 4.3 / 8.3 scope exclusions

def check_exclusions(r: Results):
    """A manual that excludes design is contradicted if correspondence / quotes show design work."""
    s = r.s
    manual_claims = [c for c in claims_where(s, predicate="excluded")
                     if s.by_path[c["source_file"]]["category"] == "Manual" and re.search(r"design|8\.3", c["quote"], re.I)
                     and re.search(r"exclu|not applicable", c["quote"], re.I) and not re.search(r"TBD|confirm|review", c["quote"])]
    if not manual_claims:
        return
    # newest manual version wins (status/version picked up by ingest)
    manual_claims.sort(key=lambda c: (s.by_path[c["source_file"]].get("version_key") or [0, 0]), reverse=True)
    claim = manual_claims[0]
    against = []
    for p, sg in s.find_segments(r"\bdesign (this|it|one|for us|the)\b|\bdesign(ed)? by (us|avonbrook)\b|\bdesign by\b|"
                                 r"no drawing|only (have )?(an |the )?envelope|envelope sketch|\bwen designed\b"):
        e = s.by_path[p]
        if e["category"] in ("Manual", "Procedure", "Policy"):
            continue
        against.append(ev(p, sg["loc"], sg["text"], f"{e['category'].lower()} showing design work"))
    if against:
        doubts = [ev(c["source_file"], c["loc"], c["quote"], "company's own doubt")
                  for c in claims_where(s, predicate="excluded", quote_rx=r"not sure|still holds|warrants")]
        r.add("exclusions", "Design (8.3) exclusion in the quality manual is contradicted by design work for a customer",
              "major", ["8.3", "4.3"],
              "The manual excludes design because products are built to customer drawings. Correspondence and quotes "
              "show a customer supplied only an envelope sketch and Avonbrook was asked to design the part. An "
              "exclusion is only valid if the activity is genuinely not done; this one is likely invalid and would "
              "block Stage 1. Top management must decide: include 8.3 (and write a design procedure) or stop design work.",
              claim=claim, verdict="contradicted", against=against[:8], support=doubts[:2],
              action="Management decision on 8.3 scope before the Stage 1 audit; record it in the manual.")


# ------------------------------------------------------------------ count claims (memo numbers)

def check_count_claims(r: Results):
    s = r.s
    for c in s.claims:
        if c["predicate"] not in ("count", "progress_count") or s.by_path[c["source_file"]]["category"] == "Register":
            continue
        q = c["quote"].lower()
        v = c["value"] if isinstance(c["value"], dict) else {}
        n = numval(v.get("count_text", "")) if c["predicate"] == "count" else v.get("done")
        metric = None
        if "instrument" in q and "overdue" in q and "instruments_overdue" in r.metrics:
            metric, actual, evid = "instruments overdue", r.metrics["instruments_overdue"]["count"], r.metrics["instruments_overdue"]["evidence"]
        elif "awareness" in q and "awareness" in r.metrics and c["predicate"] == "progress_count":
            m = r.metrics["awareness"]
            metric, actual, evid = "ISO awareness", (m["done"], m["total"]), [m["evidence"]]
            n = (v.get("done"), v.get("total"))
        elif "ticket" in q and "lapsed" in q and "tickets_lapsed" in r.metrics:
            metric, actual, evid = "welder tickets lapsed", r.metrics["tickets_lapsed"]["count"], r.metrics["tickets_lapsed"]["evidence"]
        if metric is None or n is None:
            continue
        if n == actual:
            r.supported("count_claims", f"Claim checks out: {metric} = {n if not isinstance(n, tuple) else f'{n[0]} of {n[1]}'}",
                        c, evid[:8], ["7.1.5"] if "instrument" in metric else ["7.2", "7.3"],
                        "Recounted from the primary register; the number matches.")
        else:
            r.add("count_claims", f"Claim '{c['quote'][:60]}…' does not match the register ({actual})", "minor",
                  ["9.1"], f"Document says {n}; recount from the register gives {actual}.", claim=c, verdict="contradicted",
                  against=evid[:8])


# ------------------------------------------------------------------ 7.5 document control (from ingest)

def import_doc_control(r: Results):
    sevmap = {"major": "major", "minor": "minor", "observation": "observation"}
    for f in r.s.doc_control.get("findings", []):
        r.add("doc_control", f["title"], sevmap.get(f["severity_hint"], "observation"), ["7.5"], f["detail"],
              against=[ev(p, "file", PurePosixPath(p).name, "document") for p in f["files"]][:6], tags=[f["type"], f["id"]])


# ------------------------------------------------------------------ run

CHECKS = [check_calibration, check_containment, check_corrective_actions, check_ncr_log, check_suppliers,
          check_management_review, check_training, check_internal_audits, check_objectives, check_deadlines,
          check_exclusions, check_count_claims, import_doc_control]


def run() -> dict:
    s = Store()
    r = Results(s)
    for fn in CHECKS:
        try:
            fn(r)
        except Exception as e:  # one broken rule must not stop the rest
            print(f"  ! check {fn.__name__} failed: {type(e).__name__}: {e}")
    r.findings.sort(key=lambda f: (SEV_ORDER[f["severity"]], f["check"]))
    remap = {}
    for i, f in enumerate(r.findings, 1):
        remap[f["id"]] = f"F-{i:03d}"
        f["id"] = remap[f["id"]]
    for cs in r.claim_status.values():
        if "finding" in cs:
            cs["finding"] = remap.get(cs["finding"], cs["finding"])
    # update claims.json statuses
    claims_doc = json.loads((config.OUT_DIR / "claims.json").read_text(encoding="utf-8"))
    for c in claims_doc["claims"]:
        st = r.claim_status.get(c["id"])
        c["status"] = st["status"] if st else "unchecked"
        c["checked_by"] = st.get("finding") or st.get("verification") if st else None
    claims_doc["status_counts"] = dict(Counter(c["status"] for c in claims_doc["claims"]))
    (config.OUT_DIR / "claims.json").write_text(json.dumps(claims_doc, ensure_ascii=False, indent=1), encoding="utf-8")
    out = {"as_of": s.as_of.isoformat(), "generated_by": "pipeline/checks.py (deterministic rules)",
           "summary": {"findings": len(r.findings), "by_severity": dict(Counter(f["severity"] for f in r.findings)),
                       "by_check": dict(Counter(f["check"] for f in r.findings)), "supported_claims": len(r.verified),
                       "claim_status": claims_doc["status_counts"]},
           "findings": r.findings, "verified_claims": r.verified,
           "metrics": {k: {kk: vv for kk, vv in v.items() if kk not in ("rows", "evidence", "uses")}
                       for k, v in r.metrics.items() if k != "calibration"}}
    out["metrics"]["calibration"] = {"overdue": [o["id"] for o in r.metrics.get("calibration", {}).get("overdue", [])],
                                     "never": [o["id"] for o in r.metrics.get("calibration", {}).get("never", [])]}
    (config.OUT_DIR / "findings.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"Checks | as_of {s.as_of} | {len(r.findings)} findings {out['summary']['by_severity']} | "
          f"{len(r.verified)} supported claims")
    print(f"  claims: {claims_doc['status_counts']}")
    for f in r.findings:
        print(f"  {f['id']} [{f['severity']:11s}] {', '.join(c['id'] for c in f['clauses']):10s} {f['title']}")
    for v in r.verified:
        print(f"  {v['id']} [supported  ] {v['title']}")
    return out


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    run()
