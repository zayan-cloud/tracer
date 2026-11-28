"""Decide what each file IS, and whether we may read it at all.

Order of decisions:
1. `scope_gate`   – BEFORE opening the file, using only its path: sensitive personal
                    data, obvious junk, configured exclusions, legacy files. Files
                    stopped here are listed with a reason but never read or indexed.
2. `classify`     – AFTER extraction: filename rules, then content keywords, then
                    (optional) Claude Haiku for whatever is still unknown.

All rules are generic patterns (any small manufacturer), not answers for one dataset.
"""
from __future__ import annotations

import fnmatch
import re
from pathlib import PurePosixPath

from . import config

CATEGORIES = [
    "Manual", "Policy", "Procedure", "Register", "Log", "Record", "Report", "Certificate",
    "Email", "Invoice", "PO", "Quote", "Engineering", "Company", "Marketing", "Photo",
    "Calendar", "EDI", "OutOfScope", "Unknown",
]

# --------------------------------------------------------------- 1. scope gate

SENSITIVE = re.compile(
    r"do[_ -]?not[_ -]?share|confidential|hr[_ -]?export|payroll|salar(y|ies)|\bsin[_ -]|"
    r"social[_ -]?insurance|personal[_ -]?data|medical|disciplin|employee[_ -]?contacts", re.I)
JUNK = re.compile(
    r"fantasy|hockey[_ -]?pool|football[_ -]?pool|office[_ -]?pool|lunch|potluck|party|birthday|"
    r"\bbbq\b|secret[_ -]?santa|baby[_ -]?shower|bake[_ -]?sale", re.I)
YEAR = re.compile(r"(?<![0-9])(19[89][0-9]|20[0-9]{2})(?![0-9])")


def scope_gate(rel_path: str) -> dict | None:
    """Return a skip decision, or None if the file may be opened."""
    name = PurePosixPath(rel_path).name
    if SENSITIVE.search(rel_path):
        return {"category": "OutOfScope", "subtype": "Sensitive personal data", "status": "skipped_privacy",
                "reason": "Sensitive personal data (filename marks it as HR/confidential). "
                          "Not opened, not indexed, never sent to an LLM."}
    if JUNK.search(name):
        return {"category": "OutOfScope", "subtype": "Non-business", "status": "skipped_junk",
                "reason": "Obvious non-business file (social/personal). Not opened or indexed."}
    for pat, why in config.EXCLUDE_GLOBS:
        if fnmatch.fnmatch(name, pat):
            return {"category": "OutOfScope", "subtype": "Excluded", "status": "skipped_excluded", "reason": why}
    years = [int(y) for y in YEAR.findall(name)]
    if years and max(years) <= config.AS_OF.year - config.LEGACY_YEARS:
        return {"category": "OutOfScope", "subtype": "Legacy", "status": "skipped_legacy",
                "reason": f"Dated {max(years)} in its name: older than the {config.LEGACY_YEARS}-year review "
                          f"window before {config.AS_OF.isoformat()}. Listed, not indexed."}
    return None


# --------------------------------------------------------------- 2. classification rules

def _r(p):
    return re.compile(p, re.I)


# (pattern on the file NAME, category, subtype, confidence). First match wins.
NAME_RULES = [
    (_r(r"quality[_ -]?manual|\bqm-?\d{2,3}"), "Manual", "Quality manual", 0.95),
    (_r(r"quality[_ -]?policy"), "Policy", "Quality policy", 0.95),
    (_r(r"quality[_ -]?objectives"), "Register", "Quality objectives", 0.9),
    (_r(r"\bqp-?\d{1,3}|procedure|\bsop[_ -]|\bwi-\d|\bwpds"), "Procedure", "Procedure", 0.9),
    (_r(r"parking|cafeteria|holiday"), "OutOfScope", "Facility admin (not QMS)", 0.7),
    (_r(r"memo|letter|lettre"), "Record", "Memo / letter", 0.75),
    (_r(r"calibration[_ -]?register"), "Register", "Calibration register", 0.95),
    (_r(r"(calibration|cal)[_ -]?cert|calvero[_ -]?cert"), "Certificate", "Calibration", 0.95),
    (_r(r"iso[_ -]?9001"), "Certificate", "ISO 9001", 0.9),
    (_r(r"(^|[_ -])mtr[_ -]|mill[_ -]?(test|cert)|certificat[_ -]?usine"), "Certificate", "Mill (MTR)", 0.95),
    (_r(r"cert(ificate)?[_ -]?of[_ -]?conformance|(^|[_ -])coc([_ -.]|$)"), "Certificate", "Conformance (CoC)", 0.95),
    (_r(r"w47|weld\w*[_ -]?(cert|ticket|qual)|supervisor[_ -]?qual"), "Certificate", "Welding", 0.85),
    (_r(r"cusma[_ -]?cert"), "Certificate", "CUSMA origin", 0.85),
    (_r(r"insurance[_ -]?cert|cgl[_ -]"), "Certificate", "Insurance", 0.85),
    (_r(r"gap[_ -]?assessment|audit[_ -]?report|inspection[_ -]?20\d\d|crane[_ -]?insp"), "Report", "Audit / assessment / inspection", 0.9),
    (_r(r"project[_ -]?plan"), "Register", "Project plan", 0.9),
    (_r(r"audit[_ -]?schedule|audit[_ -]?programme"), "Register", "Internal audit programme", 0.9),
    (_r(r"training[_ -]?matrix"), "Register", "Training matrix", 0.9),
    (_r(r"supplier[_ -]?list|\basl\b"), "Register", "Approved supplier list", 0.9),
    (_r(r"drawing[_ -]?register"), "Register", "Drawing register", 0.9),
    (_r(r"equipment[_ -]?list"), "Register", "Equipment list", 0.9),
    (_r(r"clearance[_ -]?tracker|tracker"), "Register", "Tracker", 0.8),
    (_r(r"(^|[_ -])log([_ -.]|$)|_log_|invoice[_ -]?register"), "Log", "Log", 0.9),
    (_r(r"travell?er"), "Record", "Job traveller", 0.95),
    (_r(r"(^|[_ -])(ncr|car|cc)-\d"), "Record", "NCR / CAR / complaint", 0.9),
    (_r(r"(^|[_ -])fai[_ -]|final[_ -]?inspection|inspection|receiving"), "Record", "Inspection", 0.85),
    (_r(r"shift[_ -]?notes"), "Record", "Shift notes", 0.9),
    (_r(r"orientation|training"), "Record", "Training", 0.85),
    (_r(r"supplier[_ -]?eval|questionnaire|scorecard|declaration"), "Record", "Supplier evaluation", 0.85),
    (_r(r"agenda|management[_ -]?review|mgmt[_ -]?review|minutes"), "Record", "Management review", 0.85),
    (_r(r"notes|bulletin"), "Record", "Notes / bulletin", 0.7),
    (_r(r"org[_ -]?chart|orgchart|company[_ -]?profile|capability|prequal"), "Company", "Company profile", 0.85),
    (_r(r"factur|invoice|(^|[_ -])inv[-_ ]?\d|statement|duty[_ -]?summary"), "Invoice", "Invoice", 0.9),
    (_r(r"(^|[_ -])po[-_ ]?\d|purchase[_ -]?order|blanket|order[_ -]?ack|(^|[_ -])so-\d|confirmation[_ -]?commande"), "PO", "Order", 0.9),
    (_r(r"quote|(^|[_ -])q-\d\d-\d|price[_ -]?list|pricelist|pricing|pipeline|surcharge|costing"), "Quote", "Quote / pricing", 0.85),
    (_r(r"packing|bon[_ -]?de[_ -]?livraison|carton|label|pallets?"), "Record", "Shipping / receiving", 0.8),
    (_r(r"(^|[_ -])bom|bill[_ -]?of[_ -]?materials"), "Engineering", "BOM", 0.9),
    (_r(r"-d\d\d[_ -]rev|drawing|sketch"), "Engineering", "Drawing", 0.9),
    (_r(r"routing"), "Engineering", "Routing", 0.9),
    (_r(r"ecn-|spec|fiche[_ -]?technique|datasheet|hs[_ -]?notes|dpp[_ -]?data|origin[_ -]?tracker|section232|product[_ -]?overview"), "Engineering", "Spec / product data", 0.85),
    (_r(r"org[_ -]?chart|orgchart|company[_ -]?profile|capability|prequal"), "Company", "Company profile", 0.85),
    (_r(r"certif"), "Certificate", "Certificate", 0.7),
    (_r(r"promo|flyer|brochure"), "Marketing", "Marketing material", 0.85),
    (_r(r"export"), "Register", "System export", 0.7),
]

# Applied to the first part of the text when the name says nothing useful.
CONTENT_RULES = [
    (_r(r"\b(commercial\s+)?invoice\b|\bfacture\b|\bfactura\b"), "Invoice", "Invoice", 0.75),
    (_r(r"\bpurchase\s+order\b|\bbon\s+de\s+commande\b|\borden\s+de\s+compra\b"), "PO", "Order", 0.75),
    (_r(r"\bpacking\s+(list|slip)\b|\bbill\s+of\s+lading\b"), "Record", "Shipping / receiving", 0.75),
    (_r(r"\bcertificate\b|\bcertificat\b|\bcertificado\b"), "Certificate", "Certificate", 0.6),
    (_r(r"\bquotation\b|\bquote\b"), "Quote", "Quote / pricing", 0.6),
    (_r(r"\bprocedure\b|\bpurpose\b.*\bscope\b"), "Procedure", "Procedure", 0.6),
]

BY_EXT = {".eml": ("Email", "Email"), ".msg": ("Email", "Email"), ".ics": ("Calendar", "Calendar invite"),
          ".edi": ("EDI", "EDI transaction")}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".tif", ".tiff", ".bmp"}


def classify(rel_path: str, text: str, sha256: str | None = None, use_llm: bool = True) -> dict:
    p = PurePosixPath(rel_path)
    name, ext = p.name, p.suffix.lower()
    if ext in BY_EXT:
        cat, sub = BY_EXT[ext]
        return {"category": cat, "subtype": sub, "confidence": 0.99, "classified_by": "rule:extension"}
    stem = p.stem
    for rx, cat, sub, conf in NAME_RULES:
        if rx.search(stem):
            return {"category": cat, "subtype": sub, "confidence": conf, "classified_by": f"rule:name /{rx.pattern[:40]}/"}
    head = (text or "")[:1500]
    for rx, cat, sub, conf in CONTENT_RULES:
        if rx.search(head):
            return {"category": cat, "subtype": sub, "confidence": conf, "classified_by": f"rule:content /{rx.pattern[:40]}/"}
    if use_llm and sha256 and head.strip():
        from . import llm

        res = llm.classify_text(sha256, name, head, CATEGORIES)
        if res:
            return {"category": res["category"], "subtype": res.get("subtype") or res["category"],
                    "confidence": float(res.get("confidence", 0.6)), "classified_by": f"llm:{config.MODEL_CLASSIFY}"}
    if ext in IMAGE_EXT:
        return {"category": "Photo", "subtype": "Photo", "confidence": 0.5, "classified_by": "rule:extension"}
    return {"category": "Unknown", "subtype": "Unknown", "confidence": 0.0, "classified_by": "none"}


# --------------------------------------------------------------- language

FR = set("le la les des du de et est pour avec une un qui dans sur au aux ce cette nous vous par pas "
         "numéro date facture livraison commande client fournisseur montant total taxe être été selon "
         "certificat valide jusqu".split())
ES = set("el los las del con para por una que en es factura cliente proveedor fecha número total".split())
EN = set("the and of to for with is on this that are be by from as at it an or we you our "
         "date invoice order customer supplier total".split())


def detect_language(text: str) -> str:
    words = re.findall(r"[a-zàâçéèêëîïôûùüÿñ]+", (text or "").lower())
    if len(words) < 8:
        return "none" if not words else "unknown"
    fr = sum(w in FR for w in words) - sum(w in {"de", "la", "date", "total"} for w in words) * 0.5
    es = sum(w in ES for w in words) - sum(w in {"de", "la", "total", "date"} for w in words) * 0.5
    en = sum(w in EN for w in words)
    accents = len(re.findall(r"[àâçéèêëîïôûùü]", text.lower()))
    fr += accents * 0.3
    best = max(("en", en), ("fr", fr), ("es", es), key=lambda t: t[1])
    if best[1] == 0:
        return "unknown"
    second = sorted([en, fr, es])[-2]
    if best[0] != "en" and en > 0.6 * best[1]:
        return "mixed"
    if best[0] == "en" and second > 0.6 * en and second > 5:
        return "mixed"
    return best[0]
