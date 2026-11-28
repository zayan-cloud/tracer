"""Living evidence: every dated obligation in the records, with the date it turns red.

    python -m pipeline.alerts

The website lets a person pick any "as of" date and sees what is already red and what turns red
in the next 30 / 60 / 90 days. Uses only data the pipeline already extracts, with the same
thresholds as the checks. Writes out/alerts.json.

Assumption (shown on the page): nothing gets fixed after the data snapshot. An open NCR stays open,
an overdue instrument stays overdue, until a person records otherwise.
"""
from __future__ import annotations

import json
import re
import sys
from datetime import date, timedelta

from . import config
from .checks import _cert_expiry
from .store import Store, ev, to_date

NCR_RED_AFTER_DAYS = 60     # same threshold as checks.check_ncr_log
KINDS = {
    "calibration": "Calibration due",
    "certificate": "Supplier certificate expiry",
    "reevaluation": "Supplier re-evaluation due",
    "ticket": "Welder / staff qualification expiry",
    "ncr": f"Open NCR older than {NCR_RED_AFTER_DAYS} days",
    "car": "Corrective action due",
}


def item(kind, subject, red_on: date, source: dict, detail: str, start: date | None = None):
    return {"id": f"{kind}:{subject}", "kind": kind, "subject": subject, "red_on": red_on.isoformat(),
            "start": start.isoformat() if start else None, "detail": detail, "source": source, "verified": False}


def calibrations(out):
    eq = json.loads((config.OUT_DIR / "equipment.json").read_text(encoding="utf-8"))
    for i in eq["instruments"]:
        src = i["source"]
        s = ev(src["source_file"], src["loc"], src["quote"], "calibration register")
        if i["status"] == "never":
            since = to_date(i.get("in_use_since")) or date.fromisoformat(eq["as_of"])
            out.append(item("calibration", f"{i['id']} {i['name']}", since, s, "Never calibrated; in use since " + (i.get("in_use_since") or "?")))
        elif i.get("due") and i["status"] != "not_required":
            out.append(item("calibration", f"{i['id']} {i['name']}", date.fromisoformat(i["due"]), s,
                            f"Last calibrated {i.get('last_cal') or '?'}, due {i['due']}", to_date(i.get("last_cal"))))


def suppliers(s: Store, out):
    for path, t in s.tables_with(r"^supplier$|supplier name|vendor", r"iso|cert", r"status|approv"):
        sup_h, no_h = s.col(t, r"^supplier$|supplier name|vendor"), s.col(t, r"cert no|certificate no")
        exp_h, nxt_h = s.col(t, r"cert expiry|expiry"), s.col(t, r"next review|re-?eval")
        for row in t["rows"]:
            c = row["cells"]
            sup = (c.get(sup_h) or "").strip()
            if not sup or len(sup) > 70:
                continue
            loc, line = s.row_loc(path, t, row), " | ".join(f"{k}: {v}" for k, v in c.items())
            row_ev = ev(path, loc, line, "approved supplier list")
            key = next((k for k, (typ, canon) in s.names.items() if canon == sup), sup.split()[0].lower())
            certs = [e for e in s.entries("Certificate", subtype_rx=r"ISO") if key in e["name"].lower() or
                     (c.get(no_h) and c[no_h] in s.text(e["path"]))]
            best = None
            for ce in certs:
                exp, seg = _cert_expiry(s, ce["path"])
                if exp and (not best or exp > best[0]):
                    best = (exp, ev(ce["path"], seg["loc"], seg["text"], "supplier certificate"))
            if best:
                out.append(item("certificate", sup, best[0], best[1], f"ISO 9001 certificate expires {best[0]} (from the certificate)"))
            elif to_date(c.get(exp_h)):
                d = to_date(c.get(exp_h))
                out.append(item("certificate", sup, d, row_ev, f"ISO 9001 certificate expires {d} (from the supplier list; no certificate on file)"))
            nd = to_date(c.get(nxt_h)) if nxt_h else None
            if nd:
                out.append(item("reevaluation", sup, nd, row_ev, f"Next supplier review due {nd}"))
    # re-evaluation dates written in evaluation reports (e.g. "re-evaluation due ...")
    for p, sg in s.find_segments(r"re-?evaluat\w*[^.]{0,30}(due|by|before)\b"):
        d = to_date(sg["text"])
        if d and s.by_path[p]["category"] != "Email":
            out.append(item("reevaluation", re.sub(r"[_-]+", " ", s.name(p).rsplit(".", 1)[0]), d, ev(p, sg["loc"], sg["text"], "supplier evaluation"), f"Re-evaluation due {d}"))


def tickets(s: Store, out):
    for path, t in s.tables_with(r"^name$|employee", r"awareness|orientation|ticket"):
        name_h, tk_h = s.col(t, r"^name$|employee"), s.col(t, r"ticket|qualif")
        if not tk_h:
            continue
        for row in t["rows"]:
            c = row["cells"]
            who, val = c.get(name_h), c.get(tk_h, "")
            d = to_date(val)
            if who and len(who) < 50 and d:
                out.append(item("ticket", who, d, ev(path, s.row_loc(path, t, row), " | ".join(f"{k}: {v}" for k, v in c.items()), "training matrix"),
                                f"{tk_h}: {val}"))


def ncrs(s: Store, out):
    for path, t in s.tables_with(r"ncr", r"opened", r"status"):
        id_h, op_h, st_h = s.col(t, r"ncr"), s.col(t, r"opened"), s.col(t, r"status")
        for row in t["rows"]:
            c = row["cells"]
            od = to_date(c.get(op_h))
            if od and re.search(r"open", c.get(st_h, ""), re.I) and c.get(id_h):
                out.append(item("ncr", c[id_h], od + timedelta(days=NCR_RED_AFTER_DAYS),
                                ev(path, s.row_loc(path, t, row), " | ".join(f"{k}: {v}" for k, v in c.items()), "NCR log"),
                                f"Opened {od}, still open in the log", od))


def cars(s: Store, out):
    for e in s.entries("Record", subtype_rx=r"CAR"):
        fields = [f for f in s.facts if f["kind"] == "field" and f["source_file"] == e["path"]]
        due = next((f for f in fields if re.search(r"due", f["label"], re.I) and to_date(f["value"])), None)
        closed = any(re.search(r"clos|verified", f["label"], re.I) and not f["blank"] for f in fields)
        if due and not closed:
            ids = [i for typ, i in s.ents(e["name"].replace("_", " ")) if typ == "car"]
            out.append(item("car", ids[0] if ids else e["name"], to_date(due["value"]),
                            ev(e["path"], due["loc"], due["quote"], "CAR form"), f"Response due {to_date(due['value'])}; no closure recorded"))


def run():
    s = Store()
    out: list[dict] = []
    calibrations(out)
    suppliers(s, out)
    tickets(s, out)
    ncrs(s, out)
    cars(s, out)
    seen, items = set(), []
    for x in sorted(out, key=lambda x: (x["red_on"], x["id"])):
        if (x["kind"], x["subject"].lower(), x["red_on"]) not in seen:
            seen.add((x["kind"], x["subject"].lower(), x["red_on"]))
            items.append(x)
    as_of = s.as_of.isoformat()
    res = {"as_of": as_of, "rule": "An item is red from the day after its date (due date, expiry date, or NCR opened + "
           f"{NCR_RED_AFTER_DAYS} days).", "kinds": KINDS, "ncr_red_after_days": NCR_RED_AFTER_DAYS, "items": items,
           "assumption": "Nothing is fixed after the data snapshot: open items stay open until a person records otherwise.",
           "generated_by": "rules (pipeline/alerts.py), no AI"}
    (config.OUT_DIR / "alerts.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    red = sum(1 for x in items if x["red_on"] < as_of)   # red the day AFTER the due / expiry date
    print(f"alerts: {len(items)} dated items, {red} red on {as_of}")
    for k in KINDS:
        print(f"  {k:13} {sum(1 for x in items if x['kind'] == k)}")


if __name__ == "__main__":
    sys.exit(run())
