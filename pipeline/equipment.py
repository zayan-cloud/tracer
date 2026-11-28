"""Equipment view data: calibration status, timeline and a rule-based priority score.

    python -m pipeline.equipment

Uses only what the pipeline already extracted: the calibration register (via the
calibration check), findings.json and trails.json (blast radius). Nothing is invented:
fields the data does not contain (e.g. instrument criticality) are left out of the score
and named in the method note. Writes out/equipment.json.
"""
from __future__ import annotations

import json
import re
import sys
from datetime import date

from . import config
from .checks import Results, check_calibration
from .store import Store, to_date

DUE_SOON_DAYS = 30
RULE = {
    "per_30_days_overdue": 1,
    "used_to_accept_product": 10,
    "used_on_product_after_due": 10,
    "per_linked_finding": 3,
    "per_affected_job": 1,
}
METHOD = (
    "Score = 1 point per 30 days overdue (for a never-calibrated instrument: per 30 days since the register says "
    "it went into use) + 10 if it is used to accept product (named in an inspection or first-article record) + 10 "
    "if records show it used on product after its due date (or uncalibrated) + 3 per linked finding + 1 per job in "
    "its blast radius. Not in the data, so not scored: how critical each measurement is, measurement uncertainty, "
    "and spare or backup instruments. A quality professional should adjust the order."
)


def status_of(rec: dict, as_of: date) -> tuple[str, int | None]:
    """overdue | due_soon | ok | never | not_required, plus days overdue (+) / until due (-)."""
    text = f"{rec['last']} {rec['status']} {rec['notes']}"
    if re.search(r"no cal", text, re.I):
        return "not_required", None
    if re.search(r"never|not calibrated", text, re.I):
        return "never", None
    if not rec["due"]:
        return "never", None
    d = (as_of - rec["due"]).days
    if d > 0:
        return "overdue", d
    if -d <= DUE_SOON_DAYS:
        return "due_soon", d
    return "ok", d


def run():
    s = Store()
    r = Results(s)
    check_calibration(r)
    cal = r.metrics["calibration"]
    findings = json.loads((config.OUT_DIR / "findings.json").read_text(encoding="utf-8"))["findings"]
    blasts = {b["id"]: b for b in json.loads((config.OUT_DIR / "trails.json").read_text(encoding="utf-8"))["blast_radius"]}
    uses_by_id = {o["id"]: o.get("uses", []) for o in cal["overdue"] + cal["never"]}

    items = []
    for rec in cal["rows"]:
        st, days = status_of(rec, s.as_of)
        aliases = [rec["id"]] + re.findall(r"\b(?:TC-\d{2}|EQ-\d{2})\b", rec["name"])
        # Linked = the finding names the instrument in its title/explanation, or cites its register row.
        # (Not any passing mention inside a quote: one audit sentence can name several instruments.)
        def names_it(f):
            head = f"{f['title']} {f['explanation']}"
            if any(re.search(rf"\b{re.escape(a)}\b", head) for a in aliases):
                return True
            return any(e.get("quote", "").startswith(f"ID: {rec['id']} ") for e in f["evidence_against"] + f["evidence_for"])
        linked = [f for f in findings if names_it(f)]
        uses = uses_by_id.get(rec["id"], [])
        accept = [u for u in uses if re.search(r"inspection|first.article|fai|cmm", u["file"] + " " + u["quote"], re.I)
                  and s.by_path.get(u["file"], {}).get("category") == "Record"]
        after_due = any(re.search(rf"{re.escape(rec['id'])}.*(used on product after|never been calibrated)", f["title"]) for f in findings)
        blast = blasts.get(f"BLAST-{rec['id']}")
        jobs = blast["jobs"] if blast else []

        in_use_since = None
        if st == "never":
            m = re.search(r"since ([A-Za-z]{3}[a-z]* 20\d{2})", rec["notes"])
            in_use_since = to_date(m[1], end_of_period=False) if m else None
        overdue_days = days if st == "overdue" else ((s.as_of - in_use_since).days if in_use_since else 0)

        parts = {
            "overdue": (overdue_days // 30) * RULE["per_30_days_overdue"] if overdue_days > 0 else 0,
            "accept": RULE["used_to_accept_product"] if accept else 0,
            "after_due": RULE["used_on_product_after_due"] if after_due else 0,
            "findings": RULE["per_linked_finding"] * len(linked),
            "jobs": RULE["per_affected_job"] * len(jobs),
        }
        why = []
        if st == "overdue":
            why.append(f"{days} days overdue")
        elif st == "never":
            why.append("never calibrated" + (f", in use since {in_use_since:%b %Y}" if in_use_since else ""))
        elif st == "due_soon":
            why.append(f"due in {-days} days")
        if accept:
            why.append("used to accept product")
        if after_due:
            why.append("used on product after due date" if st == "overdue" else "used on product uncalibrated")
        if linked:
            why.append(f"linked to {len(linked)} finding{'s' if len(linked) != 1 else ''}")
        if jobs:
            why.append(f"{len(jobs)} job{'s' if len(jobs) != 1 else ''} in blast radius")

        items.append({
            "id": rec["id"], "name": rec["name"], "used_for": rec["used_for"],
            "last_cal": rec["last"] or None,
            "due": str(rec["due"]) if rec["due"] else None, "in_use_since": str(in_use_since) if in_use_since else None,
            "register_status": rec["status"], "certificate": rec["cert"] or None, "notes": rec["notes"] or None,
            "status": st, "days_overdue": days if st == "overdue" else None,
            "days_to_due": -days if st in ("ok", "due_soon") and days is not None else None,
            "score": sum(parts.values()), "score_parts": parts, "why": " · ".join(why) if why else "no issues found",
            "findings": [{"id": f["id"], "title": f["title"], "severity": f["severity"]} for f in linked],
            "uses": [{"file": u["file"], "loc": u["loc"], "date": u["date"], "quote": u["quote"][:160],
                      "accept": u in accept} for u in uses],
            "jobs": [{"job": j["job"], "part": j["part"], "date": j["date"], "ncr": j["ncr"]} for j in jobs],
            "parts": blast["parts"] if blast else [], "customers": [c["customer"] for c in blast["customers"]] if blast else [],
            "source": {"source_file": rec["file"], "loc": rec["loc"], "quote": rec["line"][:200]},
            "verified": False,
        })
    order = {"overdue": 0, "never": 0, "due_soon": 1, "ok": 2, "not_required": 3}
    items.sort(key=lambda x: (order[x["status"]] == 3, -x["score"], order[x["status"]], x["id"]))
    rank = 0
    for it in items:
        rank += it["status"] != "not_required"
        it["rank"] = rank if it["status"] != "not_required" else None
    counts = {k: sum(1 for x in items if x["status"] == k) for k in ("overdue", "due_soon", "ok", "never", "not_required")}
    out = {"as_of": s.as_of.isoformat(), "due_soon_days": DUE_SOON_DAYS, "rule": RULE, "method": METHOD,
           "counts": counts, "instruments": items}
    (config.OUT_DIR / "equipment.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"Equipment | {len(items)} instruments | {counts}")
    for it in items:
        print(f"  #{it['rank'] or '-':<2} {it['id']:11s} {it['status']:12s} score {it['score']:3d}  {it['why']}")
    return out


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    run()
