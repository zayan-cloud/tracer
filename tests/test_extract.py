"""Tests for Floor 2a (facts + claims). Synthetic inputs; one integration test on out/claims.json."""
import json
from pathlib import Path

import pytest

from pipeline import extract as ex

OUT = Path(__file__).resolve().parent.parent / "out"


def test_parse_dates_formats():
    got = {d["date"] for d in ex.parse_dates("due 2026-08-15, sent 9 Jul 2026, by October 16, 2026")}
    assert got == {"2026-08-15", "2026-07-09", "2026-10-16"}
    inferred = ex.parse_dates("Powder coat 06/19", default_year=2026)
    assert inferred[0]["date"] == "2026-06-19" and inferred[0]["year_inferred"]


def test_two_row_header_is_merged():
    t = {"name": "M", "headers": ["Employee", "", "Welding", ""],
         "rows": [{"row": 5, "cells": {"Employee": "Name", "col2": "Dept", "Welding": "Welder ticket", "col4": "Notes"}},
                  {"row": 6, "cells": {"Employee": "A. Person", "col2": "Shop", "Welding": "2026-05-01"}}]}
    out = ex.normalise_tables([t])[0]
    assert out["headers"] == ["Name", "Dept", "Welder ticket", "Notes"]
    assert out["rows"][0]["cells"]["Welder ticket"] == "2026-05-01"


def _entry(cat="Record", ext=".docx"):
    return {"path": "q/memo.docx", "ext": ext, "category": cat, "language": "en", "text_source": "native",
            "name_year": 2026, "doc_number": None}


def test_narrative_claims_and_provenance():
    d = {"segments": [{"loc": "para 3", "text": "4 of the 10 actions from the audit are done. "
                                                "Affected gauges were quarantined. Certificate on file for XY-CAL-004."}],
         "tables": []}
    res = ex.extract_file(_entry(), d, {})
    preds = {c["predicate"] for c in res["claims"]}
    assert {"progress_count", "quarantined", "on_file"} <= preds
    pc = next(c for c in res["claims"] if c["predicate"] == "progress_count")
    assert pc["value"]["done"] == 4 and pc["value"]["total"] == 10
    assert pc["subject_type"] == "metric" and pc["subject"].startswith("actions")
    for c in res["claims"]:
        assert c["source_file"] == "q/memo.docx" and c["loc"] == "para 3"
        assert c["verified"] is False and len(c["quote"]) <= 200
    assert any(m["id"] == "XY-CAL-004" for m in res["mentions"])


def test_register_cells_become_claims():
    d = {"segments": [], "tables": [{"name": "Reg", "headers": ["ID", "Status", "Certificate"],
                                     "rows": [{"row": 5, "cells": {"ID": "XY-CAL-009", "Status": "OK",
                                                                   "Certificate": "Lab - on file"}}]}]}
    res = ex.extract_file(_entry("Register", ".xlsx"), d, {})
    c = {(x["subject"], x["predicate"]): x["value"] for x in res["claims"]}
    assert c[("XY-CAL-009", "Certificate")] == "Lab - on file"
    assert res["facts"][0]["kind"] == "row" and res["facts"][0]["loc"] == "sheet 'Reg' row 5"


def test_form_labels_are_fields_not_claims():
    d = {"segments": [{"loc": "p.1 row 4 (ocr)", "text": "Valid To | 2027-08-14"}], "tables": []}
    res = ex.extract_file(_entry("Certificate", ".pdf"), d, {})
    assert not [c for c in res["claims"] if c["predicate"] == "valid"]
    f = next(x for x in res["facts"] if x["kind"] == "field")
    assert f["label"] == "Valid To" and f["dates"][0]["date"] == "2027-08-14"


def test_french_gets_labelled_partial_translation():
    assert ex.fr_gloss("Date d'expiration | 2026-06-30") == "Expiry date | 2026-06-30"


def test_claims_output_all_unverified():
    f = OUT / "claims.json"
    if not f.exists():
        pytest.skip("run scripts/engine.ps1 first")
    claims = json.loads(f.read_text(encoding="utf-8"))["claims"]
    assert claims and all(c["verified"] is False and
                          c["status"] in ("unchecked", "supported", "contradicted", "unverifiable") for c in claims)
    assert all(len(c["quote"]) <= 200 and c["source_file"] and c["loc"] for c in claims)
