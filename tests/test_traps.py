"""Ground-truth traps (PROMPT_1.md), used ONLY as test assertions.

The checks never contain these answers; these tests prove the generic rules find them.
Needs a full local run: scripts/ingest.ps1 then scripts/engine.ps1.
"""
import json
from pathlib import Path

import pytest

OUT = Path(__file__).resolve().parent.parent / "out"


def load(name):
    f = OUT / name
    if not f.exists():
        pytest.skip(f"{name} not built (run scripts/engine.ps1)")
    return json.loads(f.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def F():
    return load("findings.json")


@pytest.fixture(scope="module")
def T():
    return load("trails.json")


def blob(x) -> str:
    return json.dumps(x, ensure_ascii=False)


def findings_with(F, *words):
    return [f for f in F["findings"] if all(w.lower() in blob(f).lower() for w in words)]


# ---------------------------------------------------------------- trap 4: CC-26-007 root cause trail

def test_trap4_trail(T):
    tr = next(t for t in T["trails"] if t["start"]["id"] == "CC-26-007")
    assert tr["job"] == "J-26-0412" and tr["status"] == "red"
    hops = {h["type"]: h for h in tr["hops"]}
    trav = blob(hops["traveller"])
    assert "2026-06-19" in trav and "oven 185?" in trav
    assert "2026-06-29" in trav and "2026-06-30" in trav            # ship-date conflict
    log = hops["process_log"]
    assert log["status"] == "red"
    assert any("No log entry for 2026-06-19" in i for i in log["issues"])
    assert any("186" in i for i in log["issues"]) and any("184" in i for i in log["issues"])
    assert any("2026-07-02" in i and "2026-07-08" in i for i in log["issues"])
    cal = hops["calibration"]
    assert "AV-CAL-008" in cal["title"] and cal["status"] == "red"
    inv = hops["investigation"]
    assert any("wrong time window" in i for i in inv["issues"])
    later = hops["later_signal"]
    assert "Shift_Notes_week38" in blob(later) and later["status"] == "red"


def test_trap4_blast_radius_cold_oven(T):
    b = next(b for b in T["blast_radius"] if "AV-CAL-008" in b["id"])
    assert "AMB-210" in b["parts"] and b["window"]["from"] == "2025-12-31"
    cond = [b for b in T["blast_radius"] if "condition" in b["id"]]
    assert cond and "AMB-210" in cond[0]["parts"]


# ---------------------------------------------------------------- trap 5: CAR-26-011 containment

def test_trap5_containment_contradicted(F):
    f = findings_with(F, "quarantined", "CAR-26-011")
    assert f and f[0]["verdict"] == "contradicted" and f[0]["severity"] == "major"
    ev = blob(f[0]["evidence_against"])
    assert "AV-CAL-006" in ev and "NCR-26-018" in ev and "overdue_sticker_torque_wrench" in ev


def test_trap5_car_incomplete_and_8d(F):
    assert findings_with(F, "CAR-26-011", "root cause")
    assert findings_with(F, "8D", "CC-26-007")


def test_trap5_blast_radius_torque_wrench(T):
    b = next(b for b in T["blast_radius"] if b["id"] == "BLAST-AV-CAL-006")
    assert "AMB-220" in b["parts"] and b["window"]["from"] == "2026-02-28"


# ---------------------------------------------------------------- trap 7: calibration register

def test_trap7_certificates(F):
    for iid in ("AV-CAL-006", "AV-CAL-012"):
        f = findings_with(F, f"certificate is on file for {iid}")
        assert f and f[0]["verdict"] == "contradicted"
    ok = {v["title"] for v in F["verified_claims"]}
    for iid in ("AV-CAL-002", "AV-CAL-004", "AV-CAL-010"):
        assert any(iid in t for t in ok)


def test_trap7_cmm_and_overdue(F):
    f = findings_with(F, "AV-CAL-011", "never been calibrated")
    assert f and "FAI_AMB-230_CMM_printout" in blob(f[0])
    assert F["metrics"]["instruments_overdue"]["count"] == 7


# ---------------------------------------------------------------- trap 8: suppliers

def test_trap8_suppliers(F):
    alu = findings_with(F, "Alumarel", "expired 2026-06-30")
    assert alu and alu[0]["verdict"] == "contradicted" and "Certificat_ISO9001_Alumarel" in blob(alu[0])
    assert findings_with(F, "Kestwood", "grease fittings")
    assert findings_with(F, "Valdora", "2026-12-15")
    assert findings_with(F, "Valdora", "re-evaluation", "2026-11-25")
    for sup in ("Jorvantek", "Bayline"):
        f = [x for x in F["findings"] if sup in x["title"] and "not on the approved supplier list" in x["title"]]
        assert f and "PO_Log" in blob(f[0])
    assert findings_with(F, "NCR-26-006", "use as is")


# ---------------------------------------------------------------- trap 11: management review

def test_trap11_management_review(F):
    f = findings_with(F, "management review")
    assert f and f[0]["severity"] == "major"
    ev = blob(f[0]["evidence_against"])
    assert "NEEDS-ACTION" in ev and "Agenda does not cover" in ev


# ---------------------------------------------------------------- trap 14: supported memo numbers

def test_trap14_supported_claims(F):
    ok = " ".join(v["title"] for v in F["verified_claims"])
    assert "instruments overdue = 7" in ok
    assert "ISO awareness = 18 of 45" in ok
    assert "welder tickets lapsed = 3" in ok
    claims = load("claims.json")
    assert claims["status_counts"].get("supported", 0) >= 3
