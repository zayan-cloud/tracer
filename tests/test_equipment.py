"""Equipment view: the priority score is exactly the visible rule, statuses follow the dates."""
import json
from datetime import date
from pathlib import Path

import pytest

from pipeline.equipment import DUE_SOON_DAYS, RULE

OUT = Path(__file__).resolve().parent.parent / "out"


@pytest.fixture(scope="module")
def E():
    f = OUT / "equipment.json"
    if not f.exists():
        pytest.skip("run scripts/engine.ps1 first")
    return json.loads(f.read_text(encoding="utf-8"))


def test_score_is_the_visible_rule(E):
    for i in E["instruments"]:
        p = i["score_parts"]
        assert i["score"] == sum(p.values())
        assert p["findings"] == RULE["per_linked_finding"] * len(i["findings"])
        assert p["jobs"] == RULE["per_affected_job"] * len(i["jobs"])
        assert p["accept"] in (0, RULE["used_to_accept_product"])
        assert "criticality" not in json.dumps(p)          # not in the data, so not scored


def test_ranks_contiguous_and_ordered(E):
    ranked = [i for i in E["instruments"] if i["rank"] is not None]
    assert [i["rank"] for i in ranked] == list(range(1, len(ranked) + 1))
    assert all(a["score"] >= b["score"] for a, b in zip(ranked, ranked[1:]))
    assert all(i["rank"] is None for i in E["instruments"] if i["status"] == "not_required")


def test_status_follows_dates(E):
    as_of = date.fromisoformat(E["as_of"])
    for i in E["instruments"]:
        if i["status"] in ("overdue", "due_soon", "ok"):
            d = (as_of - date.fromisoformat(i["due"])).days
            expected = "overdue" if d > 0 else ("due_soon" if -d <= DUE_SOON_DAYS else "ok")
            assert i["status"] == expected, i["id"]
    counts = {k: sum(1 for i in E["instruments"] if i["status"] == k) for k in E["counts"]}
    assert counts == E["counts"]


def test_every_instrument_cites_its_register_row(E):
    for i in E["instruments"]:
        assert i["source"]["source_file"] and i["source"]["loc"] and i["id"] in i["source"]["quote"]
        assert i["verified"] is False
