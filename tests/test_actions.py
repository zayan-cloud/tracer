"""Gap-to-action: priorities follow the visible rule, drafts quote real records and stay DRAFT."""
import json
import re
from pathlib import Path

import pytest

from pipeline.actions import CUSTOMER_POINTS, MISSING_CLAUSE_POINTS, SEV_POINTS

OUT = Path(__file__).resolve().parent.parent / "out"


@pytest.fixture(scope="module")
def A():
    f = OUT / "actions.json"
    if not f.exists():
        pytest.skip("run scripts/engine.ps1 first")
    return json.loads(f.read_text(encoding="utf-8"))


def norm(t):
    return re.sub(r"\s+", " ", t or "").strip()


def source_text(path):
    import hashlib  # text cache is keyed by the file's sha256 prefix
    inv = json.loads((OUT / "inventory.json").read_text(encoding="utf-8"))
    files = inv["files"] if isinstance(inv, dict) else inv
    sha = next(f["sha256"] for f in files if f["path"] == path)
    t = json.loads((OUT / "text" / f"{sha[:16]}.json").read_text(encoding="utf-8"))
    parts = [s["text"] for s in t.get("segments", [])]
    for tb in t.get("tables", []):
        parts += [" | ".join(map(str, r)) for r in tb.get("rows", [])]
    return norm(" ".join(parts))


def test_score_is_the_visible_rule(A):
    for w in A["workstreams"]:
        sev = w["severity"]
        assert w["score_parts"]["findings"] == sum(SEV_POINTS[k] * v for k, v in sev.items())
        assert w["score_parts"]["customer"] in (0, CUSTOMER_POINTS)
        assert w["score_parts"]["missing_clauses"] == MISSING_CLAUSE_POINTS * len(w["missing_clauses"])
        assert w["score"] == sum(w["score_parts"].values())
    assert [w["rank"] for w in A["workstreams"]] == list(range(1, len(A["workstreams"]) + 1))


def test_every_finding_is_in_exactly_one_workstream(A):
    ids = [i["id"] for w in A["workstreams"] for i in w["items"]]
    findings = json.loads((OUT / "findings.json").read_text(encoding="utf-8"))["findings"]
    assert sorted(ids) == sorted(f["id"] for f in findings)


def test_dates_come_from_the_company_plan(A):
    plan = A["plan"]
    if not plan:
        pytest.skip("no company plan in the data")
    for w in A["workstreams"]:
        assert w["when"] == "Before Stage 1" or w["when"] in norm(source_text(plan["source"]["source_file"]))


def test_drafts_stay_draft_and_quote_real_records(A):
    assert A["drafts"], "expected at least one draft"
    texts = {}
    for d in A["drafts"]:
        assert d["status"] == "DRAFT" and d["verified"] is False
        kinds = {b["kind"] for s in d["sections"] for b in s["blocks"]}
        assert "todo" in kinds  # a person must complete it
        for s in d["sections"]:
            for b in s["blocks"]:
                if b["kind"] == "fact":
                    assert b["evidence"], f"fact without evidence in {d['id']}: {b['text']}"
                for e in b["evidence"]:
                    assert len(e["quote"]) <= 200 and e["verified"] is False
                    if e["source_file"] not in texts:
                        texts[e["source_file"]] = source_text(e["source_file"])
                    assert norm(e["quote"].rstrip("…")) in texts[e["source_file"]], (e["source_file"], e["quote"])
