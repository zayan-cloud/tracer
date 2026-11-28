"""Floor 1 extractors: turn each file into text segments with a location.

Every extractor returns an `Extracted` object. Each segment carries a `loc`
(page / sheet+row / paragraph / header) so that later steps can quote a short
exact string and say exactly where it came from.

Extractors never raise: problems are written to `log` and the caller moves on.
"""
from __future__ import annotations

import csv
import email
import io
import logging
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from email import policy
from pathlib import Path

logging.getLogger("pypdf").setLevel(logging.ERROR)

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".tif", ".tiff", ".bmp"}
# A PDF page with fewer real characters than this is treated as a scan.
MIN_PAGE_CHARS = 40
TL_NOTE = re.compile(r"\[TL:[^\]]*\]")
DATE_HEADER = re.compile(r"date|due|expir|valid|issued|cal\b|calibrat|since|review|evaluat|hired|start|end|ship|receiv|until", re.I)


@dataclass
class Extracted:
    kind: str                                   # pdf, docx, xlsx, eml, ...
    segments: list[dict] = field(default_factory=list)   # {"loc": str, "text": str}
    tables: list[dict] = field(default_factory=list)     # structured sheets/tables
    meta: dict = field(default_factory=dict)              # author, created, headers...
    signals: list[dict] = field(default_factory=list)     # e.g. [TL: ...] working notes
    needs_vision: list[str] = field(default_factory=list) # locs that are images/scans
    log: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n".join(s["text"] for s in self.segments if s["text"])

    def add(self, loc: str, text: str) -> None:
        text = (text or "").strip()
        if text:
            self.segments.append({"loc": loc, "text": text})
            for m in TL_NOTE.finditer(text):
                self.signals.append({"type": "working_note", "loc": loc, "quote": m.group(0)[:300]})


# ---------------------------------------------------------------- helpers

def excel_serial_to_date(n: float) -> date | None:
    """Excel stores dates as days since 1899-12-30 (e.g. 45777 -> 2025-04-30)."""
    if 20000 <= n <= 80000:
        return (datetime(1899, 12, 30) + timedelta(days=int(n))).date()
    return None


def _fmt(v) -> str:
    if v is None:
        return ""
    if isinstance(v, datetime):
        return v.date().isoformat() if v.time() == datetime.min.time() else v.isoformat(sep=" ")
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def _read_text_file(path: Path) -> str:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


# ---------------------------------------------------------------- PDF

def extract_pdf(path: Path) -> Extracted:
    from pypdf import PdfReader

    ex = Extracted("pdf")
    try:
        reader = PdfReader(str(path))
    except Exception as e:  # corrupt/encrypted
        ex.log.append(f"pdf open failed: {e}")
        return ex
    info = reader.metadata or {}
    ex.meta = {
        "pages": len(reader.pages),
        "pdf_title": _fmt(info.get("/Title")),
        "pdf_author": _fmt(info.get("/Author")),
        "pdf_created": _fmt(info.get("/CreationDate")),
        "pdf_producer": _fmt(info.get("/Producer")),
    }
    for i, page in enumerate(reader.pages, start=1):
        try:
            t = page.extract_text() or ""
        except Exception as e:
            ex.log.append(f"page {i}: text extraction failed: {e}")
            t = ""
        if len(re.sub(r"\s", "", t)) < MIN_PAGE_CHARS:
            ex.needs_vision.append(f"p.{i}")
        ex.add(f"p.{i}", t)
    return ex


# ---------------------------------------------------------------- DOCX

def extract_docx(path: Path) -> Extracted:
    import docx

    ex = Extracted("docx")
    try:
        d = docx.Document(str(path))
    except Exception as e:
        ex.log.append(f"docx open failed: {e}")
        return ex
    cp = d.core_properties
    ex.meta = {
        "author": cp.author or "",
        "created": _fmt(cp.created),
        "modified": _fmt(cp.modified),
        "last_modified_by": cp.last_modified_by or "",
        "revision": cp.revision,
        "title": cp.title or "",
    }
    # Headers/footers often hold the doc number, revision and "DRAFT" status.
    seen = set()
    for si, s in enumerate(d.sections, start=1):
        for part, name in ((s.header, "header"), (s.first_page_header, "header"), (s.footer, "footer")):
            try:
                txt = " | ".join(p.text.strip() for p in part.paragraphs if p.text.strip())
            except Exception:
                txt = ""
            if txt and (name, txt) not in seen:
                seen.add((name, txt))
                ex.add(f"{name}", txt)
    # Body in document order: paragraphs and tables interleaved.
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    para_n = 0
    table_n = 0
    for child in d.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            para_n += 1
            p = Paragraph(child, d)
            style = (p.style.name if p.style is not None else "") or ""
            text = p.text
            if style.lower().startswith("heading") and text.strip():
                text = f"# {text}"
            ex.add(f"para {para_n}", text)
        elif tag == "tbl":
            table_n += 1
            t = Table(child, d)
            rows = []
            for ri, row in enumerate(t.rows, start=1):
                cells = []
                for c in row.cells:
                    ct = c.text.strip()
                    if not cells or cells[-1] != ct:  # merged cells repeat
                        cells.append(ct)
                rows.append(cells)
                ex.add(f"table {table_n} row {ri}", " | ".join(cells))
            ex.tables.append({"name": f"table {table_n}", "rows": rows})
    return ex


# ---------------------------------------------------------------- XLSX

def _find_header_row(rows: list[list]) -> int | None:
    """First row with >= 3 non-empty text cells is the header (titles sit above)."""
    for i, r in enumerate(rows[:15]):
        texts = [v for v in r if isinstance(v, str) and v.strip()]
        if len(texts) >= 3 and len(texts) >= 0.5 * len([v for v in r if v is not None]):
            return i
    return None


def extract_xlsx(path: Path) -> Extracted:
    import openpyxl

    ex = Extracted("xlsx")
    try:
        wb = openpyxl.load_workbook(str(path), data_only=True)
    except Exception as e:
        ex.log.append(f"xlsx open failed: {e}")
        return ex
    props = wb.properties
    ex.meta = {
        "author": props.creator or "",
        "created": _fmt(props.created),
        "modified": _fmt(props.modified),
        "sheets": [{"name": ws.title, "state": ws.sheet_state} for ws in wb.worksheets],
    }
    hidden = [ws.title for ws in wb.worksheets if ws.sheet_state != "visible"]
    if hidden:
        ex.signals.append({"type": "hidden_sheet", "loc": ", ".join(hidden), "quote": f"hidden sheets: {', '.join(hidden)}"})
    for ws in wb.worksheets:
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        while rows and all(v is None for v in rows[-1]):
            rows.pop()
        h = _find_header_row(rows)
        headers = [_fmt(v) for v in rows[h]] if h is not None else []
        sheet = {"name": ws.title, "state": ws.sheet_state, "header_row": (h + 1) if h is not None else None,
                 "headers": headers, "preamble": [], "rows": []}
        for ri, r in enumerate(rows, start=1):
            if all(v is None for v in r):
                continue
            if h is not None and ri - 1 < h:
                line = " ".join(_fmt(v) for v in r if v is not None)
                sheet["preamble"].append(line)
                ex.add(f"sheet '{ws.title}' row {ri}", line)
                continue
            if h is not None and ri - 1 == h:
                ex.add(f"sheet '{ws.title}' row {ri} (header)", " | ".join(headers))
                continue
            cells = {}
            for ci, v in enumerate(r):
                if v is None:
                    continue
                key = headers[ci] if ci < len(headers) and headers[ci] else f"col{ci + 1}"
                # Serial-number dates stored as plain numbers under a date-like header.
                if isinstance(v, (int, float)) and not isinstance(v, bool) and DATE_HEADER.search(key):
                    d = excel_serial_to_date(float(v))
                    if d:
                        ex.log.append(f"{ws.title}!R{ri} '{key}': serial {v} -> {d.isoformat()}")
                        v = d
                cells[key] = _fmt(v)
            sheet["rows"].append({"row": ri, "cells": cells})
            ex.add(f"sheet '{ws.title}' row {ri}", " | ".join(f"{k}: {val}" for k, val in cells.items()))
        ex.tables.append(sheet)
    return ex


# ---------------------------------------------------------------- CSV / TXT / EDI

def extract_csv(path: Path) -> Extracted:
    ex = Extracted("csv")
    text = _read_text_file(path)
    rows = list(csv.reader(io.StringIO(text)))
    headers = rows[0] if rows else []
    sheet = {"name": path.name, "headers": headers, "rows": []}
    for ri, r in enumerate(rows[1:], start=2):
        cells = {headers[i] if i < len(headers) else f"col{i + 1}": v for i, v in enumerate(r) if v != ""}
        sheet["rows"].append({"row": ri, "cells": cells})
        ex.add(f"row {ri}", " | ".join(f"{k}: {v}" for k, v in cells.items()))
    ex.add("row 1 (header)", " | ".join(headers))
    ex.tables.append(sheet)
    return ex


def extract_txt(path: Path) -> Extracted:
    ex = Extracted("txt")
    for i, line in enumerate(_read_text_file(path).splitlines(), start=1):
        ex.add(f"line {i}", line)
    return ex


def extract_edi(path: Path) -> Extracted:
    """X12 EDI: segments end with '~', elements separated by '*'."""
    ex = Extracted("edi")
    raw = _read_text_file(path)
    segs = [s.strip() for s in raw.replace("\n", "").split("~") if s.strip()]
    for i, s in enumerate(segs, start=1):
        ex.add(f"segment {i}", s)
    st = next((s for s in segs if s.startswith("ST*")), "")
    ex.meta = {"transaction_set": st.split("*")[1] if "*" in st else "", "segments": len(segs)}
    return ex


# ---------------------------------------------------------------- EML

def extract_eml(path: Path) -> Extracted:
    ex = Extracted("eml")
    try:
        msg = email.message_from_bytes(path.read_bytes(), policy=policy.default)
    except Exception as e:
        ex.log.append(f"eml parse failed: {e}")
        return ex
    ex.meta = {k.lower(): str(msg.get(k, "")) for k in ("From", "To", "Cc", "Date", "Subject", "Message-ID")}
    for k in ("From", "To", "Cc", "Date", "Subject"):
        if msg.get(k):
            ex.add(f"header {k}", f"{k}: {msg.get(k)}")
    attachments = []
    body = None
    for part in msg.walk():
        if part.is_multipart():
            continue
        fn = part.get_filename()
        if fn:
            payload = part.get_payload(decode=True) or b""
            attachments.append({"filename": fn, "content_type": part.get_content_type(), "bytes": len(payload)})
            continue
        if part.get_content_type() == "text/plain" and body is None:
            body = part.get_content()
        elif part.get_content_type() == "text/html" and body is None:
            body = re.sub(r"<[^>]+>", " ", part.get_content())
    ex.meta["attachments"] = attachments
    # Attachments mentioned inline as text, e.g. "[Attachment: sketch.png]".
    inline = re.findall(r"\[Attachment:\s*([^\]]+)\]", body or "")
    ex.meta["attachments_mentioned"] = [a.strip() for a in inline]
    for i, line in enumerate((body or "").splitlines(), start=1):
        ex.add(f"body line {i}", line)
    return ex


# ---------------------------------------------------------------- ICS

def extract_ics(path: Path) -> Extracted:
    from icalendar import Calendar

    ex = Extracted("ics")
    try:
        cal = Calendar.from_ical(path.read_bytes())
    except Exception as e:
        ex.log.append(f"ics parse failed: {e}")
        return ex
    events = []
    for n, ev in enumerate(cal.walk("VEVENT"), start=1):
        def g(k):
            v = ev.get(k)
            if v is None:
                return ""
            return _fmt(v.dt) if hasattr(v, "dt") else str(v)

        attendees = ev.get("ATTENDEE") or []
        if not isinstance(attendees, list):
            attendees = [attendees]
        att = [{"who": str(a).replace("mailto:", ""), "name": str(a.params.get("CN", "")),
                "partstat": str(a.params.get("PARTSTAT", ""))} for a in attendees]
        e = {"summary": g("SUMMARY"), "start": g("DTSTART"), "end": g("DTEND"), "location": g("LOCATION"),
             "organizer": g("ORGANIZER").replace("mailto:", ""), "status": g("STATUS"),
             "description": g("DESCRIPTION"), "attendees": att}
        events.append(e)
        ex.add(f"event {n} summary", f"Summary: {e['summary']}")
        ex.add(f"event {n} when", f"Start: {e['start']}  End: {e['end']}  Status: {e['status']}")
        ex.add(f"event {n} organizer", f"Organizer: {e['organizer']}")
        for a in att:
            ex.add(f"event {n} attendee", f"Attendee: {a['name'] or a['who']} PARTSTAT={a['partstat']}")
        ex.add(f"event {n} description", e["description"])
    ex.meta = {"events": events}
    return ex


# ---------------------------------------------------------------- images

def extract_image(path: Path) -> Extracted:
    """No local OCR: images go to the vision model. We keep size and EXIF date."""
    ex = Extracted("image")
    try:
        from PIL import Image

        with Image.open(path) as im:
            ex.meta = {"width": im.width, "height": im.height, "format": im.format}
            exif = im.getexif()
            dt = exif.get(36867) or exif.get(306)  # DateTimeOriginal / DateTime
            if dt:
                ex.meta["exif_datetime"] = str(dt)
    except Exception as e:
        ex.log.append(f"image open failed: {e}")
    ex.needs_vision.append("image")
    return ex


EXTRACTORS = {
    ".pdf": extract_pdf, ".docx": extract_docx, ".xlsx": extract_xlsx, ".xlsm": extract_xlsx,
    ".csv": extract_csv, ".txt": extract_txt, ".edi": extract_edi, ".eml": extract_eml, ".ics": extract_ics,
}


def extract(path: Path) -> Extracted:
    ext = path.suffix.lower()
    if ext in IMAGE_EXT:
        return extract_image(path)
    fn = EXTRACTORS.get(ext)
    if fn is None:
        ex = Extracted("unknown")
        ex.log.append(f"no extractor for {ext}")
        return ex
    try:
        return fn(path)
    except Exception as e:  # never crash the crawl
        ex = Extracted(ext.lstrip("."))
        ex.log.append(f"extractor crashed: {type(e).__name__}: {e}")
        return ex
