"""Tests for Floor 1. Unit tests use made-up names; integration tests read out/*.json."""
import json
from datetime import date
from pathlib import Path

import pytest

from pipeline import classify as clf
from pipeline import config, doc_control, llm
from pipeline.extractors import excel_serial_to_date

OUT = Path(__file__).resolve().parent.parent / "out"


# ---------------------------------------------------------------- unit tests (generic)

def test_excel_serial_date():
    assert excel_serial_to_date(45777) == date(2025, 4, 30)
    assert excel_serial_to_date(12) is None  # a count, not a date


@pytest.mark.parametrize("path,status", [
    ("Admin/Payroll_2026.xlsx", "skipped_privacy"),
    ("x/staff_list_CONFIDENTIAL.pdf", "skipped_privacy"),
    ("Misc/Office_Hockey_Pool.xlsx", "skipped_junk"),
    ("Misc/Team_Lunch_order.eml", "skipped_junk"),
    ("Old/Widget_spec_2012.pdf", "skipped_legacy"),
])
def test_scope_gate_skips(path, status):
    assert clf.scope_gate(path)["status"] == status


@pytest.mark.parametrize("path", ["Quality/QP-03_Control_of_Records_RevB.docx", "Sales/INV-26-1001.pdf",
                                  "Engineering/Bracket_Drawing_RevC.pdf", "Misc/IMG_20260101_0900.jpg"])
def test_scope_gate_allows_business_files(path):
    assert clf.scope_gate(path) is None


def test_privacy_block_stops_llm_calls():
    llm.block("deadbeef")
    with pytest.raises(PermissionError):
        llm.vision_transcribe(Path("nope.jpg"), "deadbeef", "image/jpeg", "nope.jpg")


@pytest.mark.parametrize("name,cat", [
    ("QP-09_Control_of_Outputs_RevA.docx", "Procedure"),
    ("Supplier_ISO9001_cert.pdf", "Certificate"),
    ("MTR_Heat_12345.pdf", "Certificate"),
    ("Facture_FA-27-0001.pdf", "Invoice"),
    ("PO-27-0001_Acme.pdf", "PO"),
    ("NCR-27-001_burr.pdf", "Record"),
    ("Company_Capability_Statement.pdf", "Company"),
    ("note.eml", "Email"),
])
def test_classify_by_name(name, cat):
    assert clf.classify(f"x/{name}", "", use_llm=False)["category"] == cat


def test_classify_by_content():
    assert clf.classify("x/88231.pdf", "COMMERCIAL INVOICE No. 88231", use_llm=False)["category"] == "Invoice"


def test_language():
    assert clf.detect_language("Le certificat est valide jusqu'au 30 juin pour la livraison des pièces "
                               "et la facture du fournisseur") == "fr"
    assert clf.detect_language("The supplier shall provide a certificate of conformance with each order "
                               "and the invoice") == "en"


def test_version_and_status_parsing():
    v = doc_control.parse_version("Manual_v0-1_FINAL.docx", "Manual v0.1 DRAFT")
    assert v["version"] == "v0.1"
    assert v["status_in_name"] == "FINAL" and v["status_in_document"] == "DRAFT"
    assert doc_control.parse_version("PART-100-D01_RevC.pdf")["version"] == "RevC"
    assert doc_control.doc_number("QM-002_Quality_Manual.docx") == "QM-002"


def test_doc_control_flags_stale_final():
    def entry(name, ver, st_name, st_doc, sha):
        v = doc_control.parse_version(name)
        return {"path": f"q/{name}", "name": name, "sha256": sha, "status": "parsed", "category": "Manual",
                "subtype": "", "doc_number": doc_control.doc_number(name), "title": "Quality Manual",
                **v, "status_in_name": st_name, "status_in_document": st_doc,
                "status_label": st_doc or st_name, "created": None}
    inv = [entry("Quality_Manual_v1-0_FINAL.docx", "v1.0", "FINAL", None, "a"),
           entry("QM-009_Quality_Manual_v1-1_DRAFT.docx", "v1.1", "DRAFT", "DRAFT", "b")]
    dc = doc_control.build(inv, {}, {})
    assert any(f["type"] == "version_conflict" for f in dc["findings"])


# ---------------------------------------------------------------- integration (needs a run)

def _load(name):
    f = OUT / name
    if not f.exists():
        pytest.skip(f"{name} not built yet (run scripts/ingest.ps1)")
    return json.loads(f.read_text(encoding="utf-8"))


def test_every_file_accounted_for():
    cov = _load("coverage.json")
    n = cov["parsed"] + cov["needs_vision"] + cov["empty"] + cov["errors"] + sum(cov["skipped"].values())
    assert n == cov["total_files"]
    assert cov["errors"] == 0


def test_sensitive_files_never_read():
    inv = _load("inventory.json")
    skipped = [e for e in inv if e["status"].startswith("skipped")]
    assert any(e["status"] == "skipped_privacy" for e in skipped)
    for e in skipped:
        assert "title" not in e and "signals" not in e  # no content captured at all
        assert not (config.OUT_DIR / "text" / f"{e['sha256'][:16]}.json").exists()


def test_every_entry_unverified_and_quotes_short():
    inv = _load("inventory.json")
    dc = _load("doc_control.json")
    assert all(e["verified"] is False for e in inv)
    assert all(f["status"] == "proposed" and f["verified"] is False for f in dc["findings"])
    for e in inv:
        for s in e.get("signals") or []:
            assert len(s["quote"]) <= 200
        assert len(e.get("title") or "") <= 120
