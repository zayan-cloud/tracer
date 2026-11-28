"""Floor 2a: facts and claims, with provenance, from the text that ingest extracted.

    python -m pipeline.extract [--only FOLDER ...] [--samples N]

FACTS  = what a record says, as structured data:
         - one "row" fact per register/log row (typed fields: dates parsed)
         - "field" facts for label/value pairs on forms, certificates, travellers, emails
         - an entity index: every mention of an instrument, job, NCR/CAR, PO, part,
           document number, supplier, person ... with file, location and a short quote
CLAIMS = statements a document makes ABOUT the quality system that can be checked
         ("certificate on file", "ISO 9001 - valid", "6 of the 14 actions are done",
          "quarantined affected equipment", "design excluded", "actions come from ...").
         Claim(subject, predicate, value, asserted_by_doc) + location + exact quote.

Every fact and claim keeps: source_file, location (page / sheet+row / paragraph),
a short exact quote (<= 200 chars), language (+ glossary translation if French),
confidence, verified=false. Deterministic rules only: no LLM, nothing invented.
Results are cached per file hash in out/cache/extract (local).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path, PurePosixPath

from . import config

TEXT_DIR = config.OUT_DIR / "text"
CACHE = config.CACHE_DIR / "extract"
VERSION = "v1"
MAXQ = 200

# ------------------------------------------------------------------ entity patterns (generic)

ENTITY_PATTERNS = [
    ("instrument", re.compile(r"\b[A-Z]{2,4}-CAL-\d{3}\b")),
    ("job", re.compile(r"\bJ-\d{2}-\d{4}\b")),
    ("ncr", re.compile(r"\bNCR-\d{2}-\d{3}\b")),
    ("car", re.compile(r"\bCAR-\d{2}-\d{3}\b")),
    ("complaint", re.compile(r"\bCC-\d{2}-\d{3}\b")),
    ("ecn", re.compile(r"\bECN-\d{2}-\d{3}\b")),
    ("po", re.compile(r"\b(?:PO-\d{2}-\d{4}|[A-Z]{2,4}-PO-\d{5,7}|45\d{8})\b")),
    ("sales_order", re.compile(r"\bSO-\d{2}-\d{4}\b")),
    ("quote", re.compile(r"\bQ-\d{2}-\d{3}\b")),
    ("invoice", re.compile(r"\b(?:INV-\d{2}-\d{4}|FA-\d{2}-\d{4}|[A-Z]{2,4}-INV-\d{4,6})\b")),
    ("drawing", re.compile(r"\b[A-Z]{2,5}-\d{3}-D\d{2}\b")),
    ("part", re.compile(r"\b(?:AMB|HTX)-\d{2,3}\b")),
    ("document", re.compile(r"\b(?:QM|QP|WI|SOP|WPDS)-\d{1,3}\b")),
    ("lot", re.compile(r"\b(?:lot|lots?)\s+([A-Z0-9][A-Z0-9-]{3,})\b", re.I)),
    ("heat", re.compile(r"\b(?:heat|coulée)\s*(?:no\.?|number|#|n°)?\s*[:#]?\s*([A-Z0-9]{2,}[A-Z0-9-]*\d)\b", re.I)),
    ("certificate_no", re.compile(r"\b[A-Z]{2}-EX-\d{4,5}\b")),
    ("thermocouple", re.compile(r"\bTC-\d{2}\b")),
    ("clause", re.compile(r"(?:(?<=clause )|(?<=clause\s)|(?<=cl\. )|(?<=§))(?:10|[4-9])\.\d{1,2}(?:\.\d)?\b", re.I)),
]

# Claim predicates in narrative text: (predicate, regex). Sentence-level, generic.
CLAIM_RULES = [
    ("progress_count", re.compile(r"\b(\d{1,3})\s*(?:of|out of|/)\s*(?:the\s+)?(\d{1,3})\b(?!\s*(?:mm|cm|kg|%))", re.I)),
    ("count", re.compile(r"\b(\d{1,3}|one|two|three|four|five|six|seven|eight|nine|ten)\s+(?:instruments?|actions?|audits?|"
                         r"tickets?|welders?|procedures?|people|employees|findings|nonconformities|suppliers?)\b[^.]{0,40}?"
                         r"\b(overdue|lapsed|expired|done|complete[d]?|approved|scheduled|open|closed|held|trained|not)\b", re.I)),
    ("on_file", re.compile(r"\bon file\b|\bfiled\b|\bon record\b", re.I)),
    ("valid", re.compile(r"\b(?:is |are |remains? )?(?:valid|current|in date|up to date)\b", re.I)),
    ("quarantined", re.compile(r"\bquarantin\w*|\bsegregat\w*|\bremoved from (?:use|service)\b|\btagged out\b", re.I)),
    ("excluded", re.compile(r"\bexclu\w+|\bnot applicable\b|\bdoes not apply\b", re.I)),
    ("derived_from", re.compile(r"\b(?:come|comes|came|derived|taken|based|built|drawn)\s+(?:directly\s+)?(?:from|on)\b", re.I)),
    ("completed", re.compile(r"\b(?:completed|implemented|closed|in place|carried out|held|conducted|done)\b", re.I)),
    ("approved", re.compile(r"\b(?:approved|signed|authori[sz]ed)\b", re.I)),
    ("trained", re.compile(r"\b(?:trained|qualified|certified|competent|ticketed)\b", re.I)),
    ("calibrated", re.compile(r"\bcalibrat\w+\b", re.I)),
    ("required_by", re.compile(r"\b(?:requires?|required|wants?|expects?|must|need(?:s|ed)? to)\b.{0,60}\b(?:before|by|within|prior to)\b", re.I)),
    ("deadline", re.compile(r"\b(?:due|deadline|by|within|no later than)\b\s+(?:\d|the\s+\d|[A-Z][a-z]{2,8}\s+\d)", re.I)),
    ("status_word", re.compile(r"\b(?:overdue|lapsed|expired|open|pending|not (?:yet )?(?:started|held|written|recorded|approved))\b", re.I)),
]

# Register columns whose cells are assertions about the quality system.
CLAIM_HEADERS = re.compile(
    r"status|certificate|cert\b|cert expiry|expiry|valid|basis|approv|result|ticket|qualif|training|awareness|"
    r"orientation|evaluation|next review|due|disposition|containment|root cause|corrective|closed|verified|"
    r"auditor|completed|done|signed|minutes|decision", re.I)
ROWKEY_HEADERS = re.compile(r"^(id|code|no\.?|#|ncr|car|job|instrument|employee|name|supplier|vendor|action|audit|"
                            r"document|drawing|part|po|invoice|item|ref)\b", re.I)
NARRATIVE_CATS = {"Manual", "Policy", "Procedure", "Record", "Report", "Email", "Company", "Certificate",
                  "Register", "Log", "Quote", "Calendar", "Engineering", "Marketing"}

MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
MONTHS.update({"janv": 1, "févr": 2, "fevr": 2, "mars": 3, "avr": 4, "mai": 5, "juin": 6, "juil": 7, "août": 8,
               "aout": 8, "sept": 9, "oct": 10, "nov": 11, "déc": 12, "dec": 12})

# Glossary for French labels (partial, deterministic). Full translation needs a model
# and a human check; we never present a guess as a translation.
FR_GLOSSARY = [
    ("Date d'expiration", "Expiry date"), ("Date d'entrée en vigueur", "Effective date"),
    ("Numéro de certificat", "Certificate number"), ("Portée de la certification", "Scope of certification"),
    ("Organisme certifié", "Certified organization"), ("Organisme de certification", "Certification body"),
    ("Ce certificat est valide du", "This certificate is valid from"), (" au ", " to "),
    ("Bon de livraison", "Delivery note"), ("Facture", "Invoice"), ("Quantité", "Quantity"),
    ("Coulée", "Heat"), ("Nuance", "Grade"), ("Fournisseur", "Supplier"), ("Client", "Customer"),
    ("Commande", "Order"), ("Date de livraison", "Delivery date"), ("Prix unitaire", "Unit price"),
    ("Certificat d'usine", "Mill certificate"), ("Certificat", "Certificate"), ("renouvellement", "renewal"),
    ("reporté", "postponed"), ("Signature autorisée", "Authorized signature"), ("Norme", "Standard"),
    ("Systèmes de management de la qualité", "Quality management systems"), ("valide", "valid"),
]


def fr_gloss(text: str) -> str | None:
    out, hit = text, False
    for fr, en in FR_GLOSSARY:
        if fr.lower() in out.lower():
            out = re.sub(re.escape(fr), en, out, flags=re.I)
            hit = True
    return out if hit else None


# ------------------------------------------------------------------ helpers

def q(text: str, n: int = MAXQ) -> str:
    t = re.sub(r"\s+", " ", text or "").strip()
    return t if len(t) <= n else t[: n - 1] + "…"


def sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?;])\s+(?=[A-Z0-9\"'(])|\n+", text)
    return [p.strip() for p in parts if len(p.strip()) >= 8]


def parse_dates(text: str, default_year: int | None = None) -> list[dict]:
    """ISO, 'd Mon yyyy', 'Mon d, yyyy', 'Mon yyyy', 'mm/dd' (year inferred, flagged)."""
    out = []
    for m in re.finditer(r"\b(20\d{2})-(\d{2})-(\d{2})\b", text):
        try:
            out.append({"raw": m.group(0), "date": date(int(m[1]), int(m[2]), int(m[3])).isoformat()})
        except ValueError:
            pass
    for m in re.finditer(r"\b(\d{1,2})\s+([A-Za-zéû]{3,9})\.?\s+(20\d{2})\b", text):
        mo = MONTHS.get(m[2].lower()[:4]) or MONTHS.get(m[2].lower()[:3])
        if mo:
            try:
                out.append({"raw": m.group(0), "date": date(int(m[3]), mo, int(m[1])).isoformat()})
            except ValueError:
                pass
    for m in re.finditer(r"\b([A-Z][a-z]{2,8})\.?\s+(\d{1,2}),?\s+(20\d{2})\b", text):
        mo = MONTHS.get(m[1].lower()[:3])
        if mo:
            try:
                out.append({"raw": m.group(0), "date": date(int(m[3]), mo, int(m[2])).isoformat()})
            except ValueError:
                pass
    if default_year:
        for m in re.finditer(r"(?<![\d/])(\d{2})/(\d{2})(?![\d/])", text):
            mo, d = int(m[1]), int(m[2])
            if 1 <= mo <= 12 and 1 <= d <= 31:
                try:
                    out.append({"raw": m.group(0), "date": date(default_year, mo, d).isoformat(), "year_inferred": True})
                except ValueError:
                    pass
    return out


def find_entities(text: str, names: dict[str, tuple[str, str]]) -> list[tuple[str, str]]:
    found = []
    for etype, rx in ENTITY_PATTERNS:
        for m in rx.finditer(text):
            val = (m.group(1) if m.groups() else m.group(0)).strip()
            if etype == "part" and re.match(r"[A-Z]{2,5}-\d{3}-D", text[m.start():m.end() + 3]):
                continue
            found.append((etype, val.upper() if etype not in ("lot", "heat") else val))
    low = text.lower()
    for token, (etype, canon) in names.items():
        if re.search(r"(?<![a-z])" + re.escape(token) + r"(?![a-z])", low):
            found.append((etype, canon))
    seen, out = set(), []
    for f in found:
        if f not in seen:
            seen.add(f)
            out.append(f)
    return out


def normalise_tables(tables: list[dict]) -> list[dict]:
    """Fix two-row headers (group row above the real header, e.g. 'Welding' / 'Welder ticket')."""
    out = []
    for t in tables:
        hdr = t.get("headers") or []
        rows = t.get("rows") or []
        if hdr and rows and sum(1 for h in hdr if not h) >= 0.3 * len(hdr):
            first = rows[0]["cells"]
            vals = list(first.values())
            if vals and all(isinstance(v, str) and not re.match(r"^[\d\-/.: ]+$|^✓$", v) for v in vals) and len(vals) >= 3:
                new_hdr = []
                for i, h in enumerate(hdr):
                    k = h if h else f"col{i + 1}"
                    sub = first.get(k)
                    new_hdr.append(sub or h or f"col{i + 1}")
                mapping = {(h if h else f"col{i + 1}"): new_hdr[i] for i, h in enumerate(hdr)}
                new_rows = [{"row": r["row"], "cells": {mapping.get(k, k): v for k, v in r["cells"].items()}} for r in rows[1:]]
                t = {**t, "headers": new_hdr, "rows": new_rows, "header_rows": 2}
        out.append(t)
    return out


def doc_year(entry: dict, text: str) -> int | None:
    if entry.get("name_year"):
        return entry["name_year"]
    ys = Counter(int(y) for y in re.findall(r"\b(20[12]\d)\b", text[:3000]))
    return ys.most_common(1)[0][0] if ys else None


# ------------------------------------------------------------------ name dictionary from registers

def build_names(docs: list[tuple[dict, dict]]) -> dict[str, tuple[str, str]]:
    """Supplier / customer / person names from registers, so mentions in prose can be linked."""
    names: dict[str, tuple[str, str]] = {}
    stop = {"inc", "inc.", "ltd", "ltd.", "co", "co.", "corp", "the", "steel", "service", "industrial", "supply",
            "precision", "works", "example", "systems", "group", "company", "limited", "llc", "s.a.", "de", "c.v."}
    for entry, d in docs:
        for t in normalise_tables(d.get("tables") or []):
            for h in t.get("headers") or []:
                hl = (h or "").lower()
                if re.search(r"country|origin|location|address|city|province|state|code|\bid\b|\bno\b|number|email|"
                             r"phone|terms|currency", hl):
                    continue
                etype = ("supplier" if re.fullmatch(r"(supplier|vendor)[ _]?(name)?|fournisseur|nom du fournisseur", hl) else
                         "customer" if re.fullmatch(r"(customer|client)[ _]?(name)?", hl) else
                         "person" if re.search(r"^(employee|name|owner|auditor|assigned)", hl) and "Training" in entry["path"] + entry.get("subtype", "") else None)
                if not etype:
                    continue
                for r in t["rows"]:
                    v = (r["cells"].get(h) or "").strip()
                    if not v or len(v) > 60 or re.search(r"\d{3,}", v):
                        continue
                    if etype == "person":
                        first = re.sub(r"\(.*?\)", "", v).split()[0] if v.split() else ""
                        full = re.sub(r"\s+", " ", re.sub(r"\(.*?\)", "", v)).strip()
                        if len(full) >= 5:
                            names[full.lower()] = ("person", full)
                        continue
                    key = next((w for w in re.split(r"[\s,()]+", v.lower()) if w and w not in stop and len(w) >= 4), None)
                    if key:
                        names.setdefault(key, (etype, v))
    # A name word that appears in a large share of all documents ("welding", "metals") is not
    # distinctive enough to link mentions to one supplier: drop it.
    raw = [" ".join(s["text"] for s in d["segments"]) for _, d in docs]
    texts = [t.lower() for t in raw]
    n = max(1, len(texts))
    for key in list(names):
        etype, canon = names[key]
        if etype == "person":
            continue
        df = sum(1 for t in texts if re.search(r"(?<![a-z])" + re.escape(key) + r"(?![a-z])", t))
        # A real company name is written with a capital letter; an ordinary word ("welding",
        # "made", "domestic") mostly appears in lower case in running text.
        occ = [m.group(0) for t in raw for m in re.finditer(r"(?<![A-Za-z])" + re.escape(key) + r"(?![a-z])", t, re.I)]
        lower_share = sum(1 for o in occ if o[0].islower()) / max(1, len(occ))
        if df / n > 0.25 or lower_share > 0.3 or not canon[:1].isupper() or re.search(r"n/a|misc", canon, re.I):
            del names[key]
    return names


# ------------------------------------------------------------------ per-file extraction

def extract_file(entry: dict, d: dict, names: dict) -> dict:
    path = entry["path"]
    lang = entry.get("language") or d.get("language")
    ocr = (entry.get("text_source") or "").startswith(("ocr", "native+ocr"))
    base_conf = (entry.get("ocr") or {}).get("mean_conf", 0.9) if ocr else 0.95
    full_text = "\n".join(s["text"] for s in d["segments"])
    year = doc_year(entry, full_text)
    facts, claims, mentions = [], [], []

    def prov(loc, quote, conf):
        p = {"source_file": path, "loc": loc, "quote": q(quote), "language": lang,
             "confidence": round(conf, 3), "verified": False}
        if lang in ("fr", "mixed"):
            p["translation"] = fr_gloss(q(quote))
            p["translation_method"] = "glossary (partial; needs human check)" if p["translation"] else None
        return p

    # ---- row facts from tables (registers, logs, CSV exports, docx tables)
    for t in normalise_tables(d.get("tables") or []):
        hdr = [h for h in (t.get("headers") or []) if h]
        if len(hdr) < 2 or not t.get("rows"):
            continue
        key_h = next((h for h in hdr if ROWKEY_HEADERS.match(h)), hdr[0])
        sheet = t.get("name")
        for r in t["rows"]:
            cells = {k: v for k, v in r["cells"].items() if v not in ("", None)}
            if len(cells) < 2:
                continue
            rk = cells.get(key_h) or next(iter(cells.values()))
            loc = f"sheet '{sheet}' row {r['row']}" if entry["ext"] in (".xlsx", ".xlsm") else \
                  (f"row {r['row']}" if entry["ext"] == ".csv" else f"{sheet} row {r['row']}")
            line = " | ".join(f"{k}: {v}" for k, v in cells.items())
            typed = {}
            for k, v in cells.items():
                ds = parse_dates(str(v))
                typed[k] = {"value": v, "date": ds[0]["date"]} if ds and len(str(v)) <= 12 else {"value": v}
            ents = find_entities(line, names)
            facts.append({"kind": "row", "table": sheet, "row_key": rk, "row_key_header": key_h, "fields": typed,
                          "entities": [{"type": a, "id": b} for a, b in ents], **prov(loc, line, base_conf)})
            for k, v in cells.items():
                if k != key_h and CLAIM_HEADERS.search(k) and str(v).strip() not in ("-", "—"):
                    claims.append({"subject": rk, "subject_type": next((a for a, b in ents if b == str(rk).upper()), "row"),
                                   "predicate": k, "value": v, "asserted_by": path, "method": "rule:register_cell",
                                   **prov(loc, f"{key_h}: {rk} | {k}: {v}", base_conf)})

    # ---- segment-level: field facts, mentions, narrative claims
    in_table = entry["ext"] in (".xlsx", ".xlsm", ".csv")
    for s in d["segments"]:
        loc, text = s["loc"], s["text"]
        if loc.startswith("footer"):
            continue
        conf = base_conf
        ents = find_entities(text, names)
        for etype, eid in ents:
            mentions.append({"type": etype, "id": eid, "source_file": path, "loc": loc, "quote": q(text, 160)})
        if in_table:
            continue  # rows already captured as facts/claims
        # label/value pairs: "Label | value" (forms, OCR tables) or "Label: value"
        cells = [c.strip() for c in text.split(" | ")]
        pairs = []
        if 2 <= len(cells) <= 4 and len(cells) % 2 == 0 and all(len(c) <= 60 for c in cells):
            pairs = [(cells[i], cells[i + 1]) for i in range(0, len(cells), 2)]
        elif len(cells) == 1:
            m = re.match(r"^([A-Z][A-Za-zÀ-ÿ /()'.#-]{1,40}):\s*(.*)$", text)
            if m and not loc.startswith("body"):   # email headers count; email body prose does not
                pairs = [(m[1].strip(), m[2].strip())]
        for label, value in pairs:
            # a label looks like a label: starts with a capital, <= 5 words, no digits/emails/trailing punctuation
            if (not re.match(r"^[A-ZÀ-Ý]", label) or len(label.split()) > 5 or re.search(r"[\d@]|[.,;]$", label)
                    or len(label) < 2):
                continue
            fd = {"kind": "field", "label": label, "value": value, "blank": value == "",
                  "dates": parse_dates(value, year), **prov(loc, text, conf)}
            facts.append(fd)
        # narrative claims (sentences)
        if entry["category"] not in NARRATIVE_CATS:
            continue
        for sent in sentences(text):
            if len(sent) > 400:
                sent = sent[:400]
            matched = set()
            for pred, rx in CLAIM_RULES:
                m = rx.search(sent)
                if not m:
                    continue
                if pred == "valid" and re.search(r"\b(valid|válido)\s*(from|to|until|desde|hasta)\b", sent, re.I):
                    continue  # a form label ("Valid To 2027-08-14") is a field fact, not a claim
                if pred == "count" and ("progress_count" in matched or re.search(r"(stage|phase|level|step|rev)\s*$",
                                                                                   sent[:m.start()], re.I)):
                    continue
                sents_ents = find_entities(sent, names)
                subj = sents_ents[0] if sents_ents else (entry.get("doc_number") and ("document", entry["doc_number"])) \
                    or ("document", PurePosixPath(path).name)
                value = m.group(0)
                if pred == "progress_count":
                    a, b = int(m[1]), int(m[2])
                    if b == 0 or a > b or b > 500 or re.search(r"\d/\d{1,2}/|\b\d{1,2}/\d{1,2}\b", m.group(0)) and "/" in m.group(0):
                        continue
                    value = {"done": a, "total": b, "text": m.group(0)}
                    # subject = what is being counted: "6 of the 14 actions from the Meridale ..." -> "actions ..."
                    tail = re.match(r"\s*([A-Za-z][\w\- ]{2,60}?)(?=[,.;:()]|\s+(?:are|is|were|was|have|has|done|complete)\b|$)",
                                    sent[m.end():])
                    if tail:
                        subj = ("metric", tail.group(1).strip())
                elif pred == "count":
                    noun = re.search(r"(instruments?|actions?|audits?|tickets?|welders?|procedures?|people|employees|findings|"
                                     r"nonconformities|suppliers?)", m.group(0), re.I)
                    subj = ("metric", f"{noun.group(1).lower()} {m.group(2).lower()}" if noun else m.group(0))
                    value = {"count_text": m.group(1), "state": m.group(2).lower(), "text": m.group(0)}
                matched.add(pred)
                claims.append({"subject": subj[1], "subject_type": subj[0], "predicate": pred, "value": value,
                               "other_entities": [{"type": a, "id": b} for a, b in sents_ents[1:6]],
                               "dates": parse_dates(sent, year), "asserted_by": path, "method": f"rule:{pred}",
                               **prov(loc, sent, conf * 0.9)})
    return {"facts": facts, "claims": claims, "mentions": mentions}


# ------------------------------------------------------------------ run

def run(only: list[str] | None = None, samples: int = 0) -> dict:
    inv = json.loads((config.OUT_DIR / "inventory.json").read_text(encoding="utf-8"))
    readable = [e for e in inv if e["status"] in ("parsed", "parsed_ocr", "parsed_vision")]
    docs = []
    for e in readable:
        f = TEXT_DIR / f"{e['sha256'][:16]}.json"
        if f.exists():
            docs.append((e, json.loads(f.read_text(encoding="utf-8"))))
    names = build_names(docs)
    # Cache key includes the code version and the name dictionary (new suppliers -> re-extract).
    import hashlib
    names_hash = hashlib.sha256((Path(__file__).read_text(encoding="utf-8") +
                                 json.dumps(sorted(names.items()))).encode()).hexdigest()[:10]
    if only:
        docs = [(e, d) for e, d in docs if any(e["path"].startswith(o.strip("/")) for o in only)]
    CACHE.mkdir(parents=True, exist_ok=True)
    all_f, all_c, all_m = [], [], []
    hits = 0
    for e, d in docs:
        cf = CACHE / f"{e['sha256'][:24]}_{VERSION}_{names_hash}.json"
        if cf.exists():
            res = json.loads(cf.read_text(encoding="utf-8"))
            hits += 1
        else:
            res = extract_file(e, d, names)
            cf.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
        all_f += res["facts"]
        all_c += res["claims"]
        all_m += res["mentions"]
    for i, f in enumerate(all_f, 1):
        f["id"] = f"FACT-{i:05d}"
    for i, c in enumerate(all_c, 1):
        c["id"] = f"CLM-{i:05d}"
        c["status"] = "unchecked"   # checks.py sets supported / contradicted / unverifiable

    index = defaultdict(lambda: {"type": None, "mentions": []})
    for m in all_m:
        k = f"{m['type']}:{m['id']}"
        index[k]["type"] = m["type"]
        index[k]["id"] = m["id"]
        if len(index[k]["mentions"]) < 60:
            index[k]["mentions"].append({k2: m[k2] for k2 in ("source_file", "loc", "quote")})
    entities = sorted(({"key": k, **v, "files": sorted({x["source_file"] for x in v["mentions"]})} for k, v in index.items()),
                      key=lambda x: (x["type"], x["id"]))

    out_f = {"as_of": config.AS_OF.isoformat(), "scope": only or "all", "count": len(all_f), "facts": all_f,
             "entities": entities, "names_dictionary": {k: list(v) for k, v in sorted(names.items())}}
    out_c = {"as_of": config.AS_OF.isoformat(), "scope": only or "all", "count": len(all_c), "claims": all_c}
    suffix = "" if not only else "_partial"
    (config.OUT_DIR / f"facts{suffix}.json").write_text(json.dumps(out_f, ensure_ascii=False, indent=1), encoding="utf-8")
    (config.OUT_DIR / f"claims{suffix}.json").write_text(json.dumps(out_c, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"Extract | scope: {', '.join(only) if only else 'all'} | {len(docs)} files ({hits} from cache)")
    print(f"  facts: {len(all_f)}  ({Counter(f['kind'] for f in all_f)})")
    print(f"  claims: {len(all_c)}  by predicate: {dict(Counter(c['predicate'] for c in all_c if c['method'] != 'rule:register_cell').most_common(12))}")
    print(f"           register-cell claims: {sum(c['method'] == 'rule:register_cell' for c in all_c)}")
    print(f"  entities: {len(entities)}  by type: {dict(Counter(x['type'] for x in entities))}")
    print(f"  names dictionary: {len(names)} (suppliers/customers/people from registers)")
    if samples:
        print_samples(all_f, all_c, entities, samples)
    return {"facts": len(all_f), "claims": len(all_c), "entities": len(entities)}


def print_samples(facts, claims, entities, n):
    print("\n--- sample claims (narrative) ---")
    shown = 0
    for c in claims:
        if c["method"] != "rule:register_cell" and c["predicate"] in ("progress_count", "count", "on_file", "quarantined",
                                                                       "excluded", "derived_from", "valid", "required_by"):
            print(f"  {c['id']} [{c['predicate']}] subject={c['subject_type']}:{c['subject']}  value={c['value'] if not isinstance(c['value'], dict) else c['value']['text']}")
            print(f"      {c['source_file']} @ {c['loc']}  conf={c['confidence']}")
            print(f"      \"{c['quote']}\"")
            shown += 1
            if shown >= n:
                break
    print("\n--- sample register-cell claims ---")
    for c in [c for c in claims if c["method"] == "rule:register_cell"][:n]:
        print(f"  {c['id']} {c['subject']} | {c['predicate']} = {c['value']}   ({c['source_file'].split('/')[-1]} @ {c['loc']})")
    print("\n--- sample field facts (forms / scans) ---")
    for f in [f for f in facts if f["kind"] == "field"][:n]:
        tr = f"  [EN: {f['translation']}]" if f.get("translation") else ""
        print(f"  {f['label']} = {f['value'] or '(blank)'}   ({f['source_file'].split('/')[-1]} @ {f['loc']}, conf {f['confidence']}){tr}")
    print("\n--- busiest entities ---")
    for x in sorted(entities, key=lambda x: -len(x["files"]))[:n]:
        print(f"  {x['key']:28s} in {len(x['files'])} files")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Tracer Floor 2a: facts and claims")
    ap.add_argument("--only", nargs="*", help="limit to folders, e.g. 06_Quality 01_Company 02_Sales/Harrowgate")
    ap.add_argument("--samples", type=int, default=0)
    a = ap.parse_args()
    run(a.only, a.samples)
