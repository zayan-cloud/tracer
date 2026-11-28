"""Alerts: dates come from records, and on the snapshot date they agree with the checks."""
import json
from pathlib import Path

import pytest

OUT = Path(__file__).resolve().parent.parent / "out"


@pytest.fixture(scope="module")
def A():
    f = OUT / "alerts.json"
    if not f.exists():
        pytest.skip("run scripts/engine.ps1 first")
    return json.loads(f.read_text(encoding="utf-8"))


def red(A, kind):
    return {x["subject"] for x in A["items"] if x["kind"] == kind and x["red_on"] < A["as_of"]}


def test_every_item_cites_a_record(A):
    for x in A["items"]:
        s = x["source"]
        assert s["source_file"] and s["loc"] and s["quote"] and len(s["quote"]) <= 200
        assert x["verified"] is False


def test_calibration_red_matches_equipment_view(A):
    eq = json.loads((OUT / "equipment.json").read_text(encoding="utf-8"))
    bad = {f"{i['id']} {i['name']}" for i in eq["instruments"] if i["status"] in ("overdue", "never")}
    assert red(A, "calibration") == bad


def test_lapsed_tickets_match_training_check(A):
    m = json.loads((OUT / "findings.json").read_text(encoding="utf-8"))["metrics"]["tickets_lapsed"]
    assert red(A, "ticket") == set(m["names"])


def test_open_ncrs_red_after_threshold(A):
    for x in A["items"]:
        if x["kind"] == "ncr":
            from datetime import date
            assert (date.fromisoformat(x["red_on"]) - date.fromisoformat(x["start"])).days == A["ncr_red_after_days"]
