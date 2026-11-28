"""Shared evidence access for Floor 2 (checks + trails). Read-only over out/.

Gives checks one place to ask: "which tables look like a calibration register?",
"which documents mention AV-CAL-006?", "what does this file say at this location?".
Every piece of evidence is returned as an `ev()` dict with file, location, quote.
"""
from __future__ import annotations

import calendar
import json
import re
from datetime import date, datetime
from functools import cached_property
from pathlib import PurePosixPath

from . import config
from .extract import find_entities, normalise_tables, parse_dates

MONTHS3 = {m.lower(): i for i, m in enumerate(calendar.month_abbr) if m}


def ev(file: str, loc: str, quote: str, role: str = "", conf: float = 0.95, **extra) -> dict:
    q = re.sub(r"\s+", " ", quote or "").strip()
    return {"source_file": file, "loc": loc, "quote": q if len(q) <= 200 else q[:199] + "…",
            "role": role, "confidence": round(conf, 3), "verified": False, **extra}


def to_date(v, end_of_period: bool = True) -> date | None:
    """Parse '2026-02-28', '9 Jul 2026', 'Apr 2026', 'LAPSED May-2026', 'exp 2026-12-31', '2026-11'."""
    if v is None:
        return None
    if isinstance(v, (date, datetime)):
        return v if isinstance(v, date) else v.date()
    s = str(v)
    ds = parse_dates(s)
    if ds:
        return date.fromisoformat(ds[0]["date"])
    m = re.search(r"\b([A-Za-z]{3})[a-z]*[\s\-]+(20\d{2})\b", s)
    if m and m[1].lower() in MONTHS3:
        y, mo = int(m[2]), MONTHS3[m[1].lower()]
        return date(y, mo, calendar.monthrange(y, mo)[1] if end_of_period else 1)
    m = re.fullmatch(r"\s*(20\d{2})-(\d{2})\s*", s)
    if m:
        y, mo = int(m[1]), int(m[2])
        return date(y, mo, calendar.monthrange(y, mo)[1] if end_of_period else 1)
    return None


class Store:
    def __init__(self):
        self.as_of = config.AS_OF
        out = config.OUT_DIR
        self.inventory = json.loads((out / "inventory.json").read_text(encoding="utf-8"))
        self.by_path = {e["path"]: e for e in self.inventory}
        f = json.loads((out / "facts.json").read_text(encoding="utf-8"))
        self.facts = f["facts"]
        self.entities = {e["key"]: e for e in f["entities"]}
        self.names = {k: tuple(v) for k, v in f["names_dictionary"].items()}
        self.claims = json.loads((out / "claims.json").read_text(encoding="utf-8"))["claims"]
        dc = out / "doc_control.json"
        self.doc_control = json.loads(dc.read_text(encoding="utf-8")) if dc.exists() else {"findings": []}
        self.docs = {}
        for e in self.inventory:
            p = config.OUT_DIR / "text" / f"{e['sha256'][:16]}.json"
            if p.exists() and not e["status"].startswith("skipped"):
                d = json.loads(p.read_text(encoding="utf-8"))
                d["tables"] = normalise_tables(d.get("tables") or [])
                self.docs[e["path"]] = d

    # ------------------------------------------------------------ lookups
    def name(self, path: str) -> str:
        return PurePosixPath(path).name

    def text(self, path: str) -> str:
        d = self.docs.get(path)
        return "\n".join(s["text"] for s in d["segments"]) if d else ""

    def segments(self, path: str) -> list[dict]:
        return (self.docs.get(path) or {}).get("segments", [])

    def entries(self, category=None, subtype_rx=None, name_rx=None):
        for e in self.inventory:
            if e["path"] not in self.docs:
                continue
            if category and e["category"] not in (category if isinstance(category, (list, tuple, set)) else [category]):
                continue
            if subtype_rx and not re.search(subtype_rx, e.get("subtype") or "", re.I):
                continue
            if name_rx and not re.search(name_rx, e["name"], re.I):
                continue
            yield e

    def tables_with(self, *header_rxs: str):
        """Yield (path, table) for tables whose headers match every regex."""
        for path, d in self.docs.items():
            for t in d["tables"]:
                hdr = [h for h in (t.get("headers") or []) if h]
                if all(any(re.search(rx, h, re.I) for h in hdr) for rx in header_rxs):
                    yield path, t

    @staticmethod
    def col(t: dict, rx: str) -> str | None:
        return next((h for h in t.get("headers") or [] if h and re.search(rx, h, re.I)), None)

    def row_loc(self, path: str, t: dict, row: dict) -> str:
        ext = self.by_path[path]["ext"]
        return f"sheet '{t['name']}' row {row['row']}" if ext in (".xlsx", ".xlsm") else f"{t['name']} row {row['row']}"

    def mentions(self, etype: str, eid: str) -> list[dict]:
        return (self.entities.get(f"{etype}:{eid}") or {}).get("mentions", [])

    def find_segments(self, rx: str, paths=None, flags=re.I) -> list[tuple[str, dict]]:
        out = []
        for p in (paths or self.docs):
            for s in self.segments(p):
                if re.search(rx, s["text"], flags):
                    out.append((p, s))
        return out

    def doc_date(self, path: str) -> date | None:
        """Best date for a document: email Date header, labelled date fields, else filename."""
        e = self.by_path[path]
        if e.get("email", {}).get("date"):
            try:
                return datetime.strptime(e["email"]["date"][:31].strip(), "%a, %d %b %Y %H:%M:%S %z").date()
            except ValueError:
                pass
        for s in self.segments(path)[:25]:
            if re.match(r"^(date|issue date|report date|date started|opened|meeting date)\b", s["text"], re.I) or \
                    re.search(r"\|\s*date\s*\|", s["text"], re.I) or re.match(r"date\s*\|", s["text"], re.I):
                d = parse_dates(s["text"])
                if d:
                    return date.fromisoformat(d[0]["date"])
        ds = parse_dates(e["name"].replace("_", " "))
        if ds:
            return date.fromisoformat(ds[0]["date"])
        # a period / reporting-date line near the top ("reporting_period | 2026-09-14 to ...")
        for s in self.segments(path)[:8]:
            if re.search(r"period|week|as of", s["text"], re.I):
                d = parse_dates(s["text"])
                if d:
                    return date.fromisoformat(d[0]["date"])
        return None

    def ents(self, text: str):
        return find_entities(text, self.names)
