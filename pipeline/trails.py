"""Floor 2c: walk a job through its records like an auditor, and compute blast radius.

    python -m pipeline.trails

TRAIL (one per customer complaint found): complaint -> NCR -> job traveller ->
process log for each operation -> calibration of the instruments that process relies
on -> investigation / CAR -> later signals. Each hop is green / amber / red with the
reasons and the evidence (file, location, quote).

BLAST RADIUS: from an instrument that is overdue / never calibrated (or a process
running out of control), find every part routed through it, every job / lot / NCR on
those parts inside the bad window, and the customers who received them.

Generic rules: operations are matched to routings and logs by words and equipment IDs,
not by names from this dataset. Writes out/trails.json.
"""
from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from datetime import date, timedelta

from . import config
from .store import Store, ev, to_date

STATUS_RANK = {"green": 0, "amber": 1, "red": 2}
PROBLEM_WORDS = r"running cold|cold again|tacky|under[- ]?temp|low temp|not curing|flaking|too cold|overheat"
STOP = {"and", "the", "for", "with", "per", "check", "final", "black", "cure"}


def worst(*sts):
    return max(sts, key=lambda x: STATUS_RANK[x]) if sts else "green"


def op_words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]{4,}", text.lower()) if w not in STOP}


def hop(kind, title, status, date_=None, evidence=(), issues=(), facts=None):
    return {"type": kind, "title": title, "status": status, "date": str(date_) if date_ else None,
            "evidence": list(evidence), "issues": list(issues), "facts": facts or {}}


# ------------------------------------------------------------------ parsing helpers

def traveller_ops(s: Store, path: str, year: int) -> list[dict]:
    """Rows like 'Powder coat | 06/19 | KB | oven 185?' from an (OCR'd) traveller."""
    ops = []
    for sg in s.segments(path):
        cells = [c.strip() for c in sg["text"].split(" | ")]
        if len(cells) < 2:
            continue
        m = next((c for c in cells[1:3] if re.fullmatch(r"\d{2}/\d{2}", c)), None)
        if not m or re.search(r"\d", cells[0]) and not re.search(r"[a-z]{3}", cells[0], re.I):
            continue
        mo, dd = map(int, m.split("/"))
        try:
            d = date(year, mo, dd)
        except ValueError:
            continue
        rest = cells[cells.index(m) + 1:]
        ops.append({"operation": cells[0], "date": d, "initials": rest[0] if rest else "",
                    "note": " | ".join(rest[1:]), "loc": sg["loc"], "quote": sg["text"]})
    return ops


def log_rows(s: Store, path: str, year: int):
    """Process log rows: date + numeric setpoint/actual where present. Blank rows kept."""
    rows, setpoint, period = [], None, None
    for sg in s.segments(path):
        t = sg["text"]
        m = re.search(r"setpoint\s*\|?\s*(\d{2,4})", t, re.I)
        if m and setpoint is None and not re.match(r"\d{2}/\d{2}", t):
            setpoint = float(m[1])
        if re.search(r"period", t, re.I) and period is None:
            ds = [to_date(x) for x in re.findall(r"[A-Z][a-z]+ \d{1,2}(?:, \d{4})?", t)]
            yr = re.search(r"20\d{2}", t)
            ds = [to_date(f"{x} {yr[0]}") if yr and not re.search(r"20\d{2}", x) else to_date(x)
                  for x in re.findall(r"[A-Z][a-z]+ \d{1,2}(?:, \d{4})?", t)]
            ds = [d for d in ds if d]
            if ds:
                period = (min(ds), max(ds), sg)
        cells = [c.strip() for c in t.split(" | ")]
        if re.fullmatch(r"\d{2}/\d{2}", cells[0]):
            mo, dd = map(int, cells[0].split("/"))
            try:
                d = date(year, mo, dd)
            except ValueError:
                continue
            nums = [float(x) for x in cells[1:] if re.fullmatch(r"\d{2,4}(\.\d)?", x)]
            rows.append({"date": d, "cells": cells, "nums": nums, "blank": len(cells) == 1,
                         "loc": sg["loc"], "quote": t})
    return rows, setpoint, period


# ------------------------------------------------------------------ trail

def build_trail(s: Store, complaint_id: str, cal_rows: list[dict]) -> dict:
    hops, summary = [], []
    mentions = s.mentions("complaint", complaint_id)
    files = {m["source_file"] for m in mentions}
    # The job / part are the ones written NEXT TO the complaint ID (same line), most often.
    near = [m["quote"] for m in mentions]
    from collections import Counter
    jc = Counter(i for q in near for t, i in s.ents(q) if t == "job")
    pc = Counter(i for q in near for t, i in s.ents(q) if t == "part")
    job = jc.most_common(1)[0][0] if jc else None
    part = pc.most_common(1)[0][0] if pc else None
    if job:
        files |= {m["source_file"] for m in s.mentions("job", job)}

    # 1. complaint
    mails = sorted((f for f in files if s.by_path[f]["category"] == "Email"), key=lambda f: str(s.doc_date(f)))
    c_date = s.doc_date(mails[0]) if mails else None
    year = (c_date or s.as_of).year
    if mails:
        segs = [sg for sg in s.segments(mails[0]) if re.search(complaint_id + r"|rejected|flaking|failed|request", sg["text"], re.I)]
        hops.append(hop("complaint", f"Customer complaint {complaint_id}", "red", c_date,
                        [ev(mails[0], sg["loc"], sg["text"], "customer complaint") for sg in segs[:3]],
                        ["Customer found nonconforming product in the field."]))

    # 2. NCR(s)
    ncr_ship = None
    for p, t in s.tables_with(r"ncr", r"opened", r"description"):
        for row in t["rows"]:
            c = row["cells"]
            line = " | ".join(f"{k}: {v}" for k, v in c.items())
            if complaint_id in line or (job and job in line):
                od = to_date(c.get(s.col(t, "opened")))
                issues, st = [], "amber"
                if re.search(r"open", c.get(s.col(t, "status"), ""), re.I):
                    issues.append(f"Still open {(s.as_of - od).days if od else '?'} days; disposition "
                                  f"'{c.get(s.col(t, 'disposition'), '')}'.")
                    st = "red" if od and (s.as_of - od).days > 60 else "amber"
                m = re.search(r"shipped (20\d{2}-\d{2}-\d{2})", line)
                ncr_ship = (date.fromisoformat(m[1]), ev(p, s.row_loc(p, t, row), line, "NCR log")) if m else None
                hops.append(hop("ncr", f"NCR {c.get(s.col(t, 'ncr'))}", st, od, [ev(p, s.row_loc(p, t, row), line, "NCR log")], issues))

    # 3. traveller
    trav = [f for f in files if re.search(r"travell?er", s.by_path[f].get("subtype") or "", re.I)]
    ops = []
    for f in trav:
        ops = traveller_ops(s, f, year)
        issues, st = [], "green"
        notes = [o for o in ops if o["note"]]
        for o in notes:
            issues.append(f"Note on '{o['operation']}' ({o['date']}): '{o['note']}'.")
            st = "amber"
        ship = next((o for o in ops if re.search(r"ship", o["operation"], re.I)), None)
        if ship and ncr_ship and ship["date"] != ncr_ship[0]:
            issues.append(f"Ship date conflict: traveller says {ship['date']}, NCR log says {ncr_ship[0]}.")
            st = worst(st, "amber")
        handwritten = [sg for sg in s.segments(f)[:3] if re.search(r"\d{3}\?", sg["text"]) and not re.search(r"\|", sg["text"])]
        evid = [ev(f, o["loc"], o["quote"], "traveller row", conf=(s.by_path[f].get("ocr") or {}).get("mean_conf", 0.9)) for o in ops]
        evid += [ev(f, sg["loc"], sg["text"], "possible handwriting (OCR, confirm by eye)", conf=0.5) for sg in handwritten]
        if ship and ncr_ship:
            evid.append(ncr_ship[1])
        hops.append(hop("traveller", f"Job traveller {job}", st, ops[0]["date"] if ops else None, evid, issues,
                        {"operations": [{k: str(v) for k, v in o.items() if k in ("operation", "date", "initials", "note")} for o in ops]}))

    # 4. process logs for operations that leave a record (match op words <-> routing / log titles)
    routing = {}
    for p, t in s.tables_with(r"^op$|operation", r"equipment|gauge"):
        if part and part in t["name"]:
            for row in t["rows"]:
                routing[row["cells"].get(s.col(t, r"^operation"), "")] = (p, t, row)
    logs = [e for e in s.inventory if e["category"] == "Log" and e["path"] in s.docs and e["ext"] in (".jpg", ".png", ".pdf", ".xlsx")]
    equipment_for_op = {}
    for o in ops:
        ow = op_words(o["operation"])
        r_hit = next(((k, v) for k, v in routing.items() if ow & op_words(k)), None)
        eq = r_hit[1][2]["cells"].get(s.col(r_hit[1][1], r"equipment|gauge")) if r_hit else None
        if eq:
            equipment_for_op[o["operation"]] = eq
        for lg in logs:
            title = " ".join(sg["text"] for sg in s.segments(lg["path"])[:8])
            if not (ow & op_words(title)) or not re.search(r"log", title, re.I):
                continue
            rows, sp, period = log_rows(s, lg["path"], year)
            if not rows:
                continue
            issues, st = [], "green"
            evid = [ev(lg["path"], period[2]["loc"], period[2]["text"], "log period")] if period else []
            on_day = [rw for rw in rows if rw["date"] == o["date"]]
            if not on_day:
                st = "red"
                issues.append(f"No log entry for {o['date']} (the day of '{o['operation']}')"
                              + (f"; the log only starts {period[0]}." if period and period[0] > o["date"] else "."))
            window_end = o["date"] + timedelta(days=21)
            dev = [rw for rw in rows if sp and rw["nums"] and len(rw["nums"]) >= 2 and abs(rw["nums"][1] - sp) / sp > 0.05
                   and rw["date"] <= window_end + timedelta(days=30)]
            for rw in dev:
                issues.append(f"{rw['date']}: actual {rw['nums'][1]:g} vs setpoint {sp:g} ({rw['nums'][1] - sp:+g}).")
                evid.append(ev(lg["path"], rw["loc"], rw["quote"], "out of tolerance"))
                st = "red"
            blanks = [rw for rw in rows if rw["blank"]]
            if blanks:
                issues.append(f"Blank entries: {', '.join(str(b['date']) for b in blanks)}.")
                evid += [ev(lg["path"], b["loc"], b["quote"], "blank row") for b in blanks]
                st = worst(st, "amber")
            if r_hit:
                rp, rt, rr = r_hit[1]
                evid.append(ev(rp, s.row_loc(rp, rt, rr), " | ".join(f"{k}: {v}" for k, v in rr["cells"].items()), "routing"))
            hops.append(hop("process_log", f"{lg['name']} for '{o['operation']}' on {o['date']}", st, o["date"], evid, issues,
                            {"setpoint": sp, "rows": len(rows), "equipment": eq}))

            # 5. calibration of instruments behind this process (equipment in 'Used for' or instrument named in log)
            log_text = s.text(lg["path"])
            for cr in cal_rows:
                linked = (eq and eq in cr["used_for"]) or any(a in log_text for a in re.findall(r"\bTC-\d{2}\b", cr["name"]))
                if not linked:
                    continue
                st2, iss2 = "green", []
                if cr["due"] and cr["due"] < o["date"]:
                    st2 = "red"
                    iss2.append(f"{cr['id']} ({cr['name']}) was overdue on {o['date']} (due {cr['due']}), so the "
                                "recorded temperatures cannot be trusted.")
                elif re.search(r"never", cr["last"], re.I):
                    st2, iss2 = "red", [f"{cr['id']} never calibrated."]
                hops.append(hop("calibration", f"Calibration of {cr['id']} ({cr['name']})", st2, cr["due"],
                                [ev(cr["file"], cr["loc"], cr["line"], "calibration register")], iss2))

    # 6. investigation / CAR
    inv = [f for f in files if s.by_path[f]["category"] == "Record" and re.search(r"NCR|CAR|complaint", s.by_path[f].get("subtype") or "")
           and not re.search(r"travell?er", s.by_path[f].get("subtype") or "", re.I)]
    prod_dates = [o["date"] for o in ops if not re.search(r"ship|inspect", o["operation"], re.I)]
    for f in inv:
        segs = s.segments(f)
        txt = s.text(f)
        issues, st = [], "amber"
        months = re.findall(r"\b(early|mid|late)?\s*(January|February|March|April|May|June|July|August|September|October|November|December)\b", txt)
        if months and prod_dates:
            mnames = {m[1] for m in months}
            pm = {d.strftime("%B") for d in prod_dates}
            if not (mnames & pm):
                issues.append(f"Investigation looks at {', '.join(' '.join(x).strip() for x in months)}, but production "
                              f"was {min(prod_dates)}–{max(prod_dates)}: wrong time window.")
                st = "red"
        if re.search(r"to be continued|conclusion:\s*$", txt, re.I | re.M) or re.search(r"root cause:\s*$", txt, re.I | re.M):
            issues.append("No conclusion / root cause recorded.")
            st = "red"
        keyseg = [sg for sg in segs if re.search(r"oven|log|cal|conclusion|continued|window|batch", sg["text"], re.I)][:5]
        hops.append(hop("investigation", f"Investigation: {s.by_path[f]['name']}", st, s.doc_date(f),
                        [ev(f, sg["loc"], sg["text"], "investigation") for sg in keyseg], issues))

    # 7. later signals: same process, problem words, after shipment, with no NCR raised
    proc_words = set().union(*[op_words(o["operation"]) for o in ops if re.search(r"coat|oven|weld|heat|cure|paint", o["operation"], re.I)]) or set()
    proc_words |= {"oven"} if any("coat" in w for w in proc_words) else set()
    ship_d = max((o["date"] for o in ops), default=None)
    for p, d in s.docs.items():
        if p in files:
            continue
        dd = s.doc_date(p)
        hits = [sg for sg in d["segments"] if re.search(PROBLEM_WORDS, sg["text"], re.I) and op_words(sg["text"]) & proc_words]
        if hits and dd and ship_d and dd > ship_d:
            later_ncr = []
            for p2, t in s.tables_with(r"ncr", r"opened", r"description"):
                for row in t["rows"]:
                    od = to_date(row["cells"].get(s.col(t, "opened")))
                    if od and od >= dd and op_words(row["cells"].get(s.col(t, "description"), "")) & proc_words:
                        later_ncr.append(row)
            hops.append(hop("later_signal", f"Same condition reported again ({s.by_path[p]['name']}, {dd})",
                            "red" if not later_ncr else "amber", dd,
                            [ev(p, sg["loc"], sg["text"], "later report") for sg in hits[:3]],
                            ["The process problem was seen again after this job, and no NCR was raised: product "
                             "processed since then is at risk."] if not later_ncr else []))

    for h in hops:
        summary += h["issues"]
    return {"id": f"TRAIL-{complaint_id}", "start": {"type": "complaint", "id": complaint_id}, "job": job, "part": part,
            "status": worst(*[h["status"] for h in hops]) if hops else "amber", "hops": hops, "issues": summary,
            "equipment": equipment_for_op}


# ------------------------------------------------------------------ blast radius

def job_records(s: Store):
    """Every (job, part, date, source) we can find: NCR log rows, travellers, inspection reports..."""
    recs = []
    for p, t in s.tables_with(r"ncr", r"opened", r"part"):
        for row in t["rows"]:
            c = row["cells"]
            job = next((i for ty, i in s.ents(c.get(s.col(t, r"job"), "")) if ty == "job"), None)
            part = next((i for ty, i in s.ents(c.get(s.col(t, r"part"), "")) if ty == "part"), None)
            if part:
                recs.append({"job": job, "part": part, "date": to_date(c.get(s.col(t, "opened"))), "ncr": c.get(s.col(t, "ncr")),
                             "ev": ev(p, s.row_loc(p, t, row), " | ".join(f"{k}: {v}" for k, v in c.items()), "NCR log")})
    for e in s.inventory:
        if e["path"] not in s.docs or e["category"] not in ("Record", "PO", "Invoice"):
            continue
        txt = s.text(e["path"])
        ents = s.ents(txt)
        jobs = [i for t, i in ents if t == "job"]
        parts = [i for t, i in ents if t == "part"]
        if jobs and parts:
            recs.append({"job": jobs[0], "part": parts[0], "date": s.doc_date(e["path"]), "ncr": None,
                         "ev": ev(e["path"], "p.1", txt[:180], e.get("subtype") or e["category"])})
    return recs


def customers_for(s: Store, part: str) -> dict[str, list]:
    """Customers on commercial documents (orders, invoices, quotes) that carry this part."""
    out, canon = defaultdict(list), {}
    for m in s.mentions("part", part):
        e = s.by_path[m["source_file"]]
        # one order / invoice per file (not price lists or pipelines, which list every customer)
        if e["category"] not in ("PO", "Invoice") or e["ext"] not in (".pdf", ".edi"):
            continue
        head = " ".join(sg["text"] for sg in s.segments(m["source_file"])[:12])   # bill-to / customer block
        for t, i in s.ents(head + " " + m["quote"]):
            if t != "customer":
                continue
            key = re.sub(r"[^a-z]", "", i.lower().replace("&", ""))
            name = canon.setdefault(key, i)
            if len(out[name]) < 2:
                out[name].append(ev(m["source_file"], m["loc"], m["quote"], f"{part} on {e['category'].lower()} for {name}"))
    return dict(out)


def blast_radius(s: Store, source_id: str, label: str, start: date, equipment: set[str], instruments: set[str],
                 why: list[dict]) -> dict:
    parts, routing_ev = set(), []
    for p, t in s.tables_with(r"^op$|operation", r"equipment|gauge"):
        eq_h = s.col(t, r"equipment|gauge")
        for row in t["rows"]:
            v = row["cells"].get(eq_h, "")
            if v and (v in equipment or v in instruments):
                part = next((i for ty, i in s.ents(t["name"]) if ty == "part"), t["name"])
                parts.add(part)
                routing_ev.append(ev(p, s.row_loc(p, t, row), " | ".join(f"{k}: {v2}" for k, v2 in row["cells"].items()),
                                     f"{part} routed through {v}"))
    # direct use of the instrument in records
    direct = []
    for i in instruments:
        for m in s.mentions("instrument", i):
            e = s.by_path[m["source_file"]]
            if e["category"] in ("Record", "Report") and not re.search(r"register", e["name"], re.I):
                direct.append(ev(m["source_file"], m["loc"], m["quote"], "direct use"))
    jobs = [r for r in job_records(s) if r["part"] in parts and r["date"] and start <= r["date"] <= s.as_of]
    seen, uniq = set(), []
    for r in sorted(jobs, key=lambda r: r["date"]):
        k = (r["job"], r["part"], r["ncr"])
        if k not in seen:
            seen.add(k)
            uniq.append(r)
    custs = {}
    for p in parts:
        for c, evs in customers_for(s, p).items():
            custs.setdefault(c, []).extend(evs)
    return {"id": f"BLAST-{source_id}", "source": label, "window": {"from": str(start), "to": str(s.as_of)},
            "why": why, "parts": sorted(parts), "routing": routing_ev,
            "jobs": [{"job": r["job"], "part": r["part"], "date": str(r["date"]), "ncr": r["ncr"], "evidence": r["ev"]} for r in uniq],
            "customers": [{"customer": c, "evidence": evs[:2]} for c, evs in sorted(custs.items())],
            "direct_use": direct[:10],
            "status": "proposed", "verified": False,
            "note": "Jobs listed are those with a dated record in the data room; production records are incomplete, "
                    "so the true exposure can be larger."}


# ------------------------------------------------------------------ run

def run():
    s = Store()
    from .checks import Results, check_calibration
    r = Results(s)
    check_calibration(r)
    cal = r.metrics["calibration"]
    trails = []
    complaints = sorted({e["id"] for k, e in s.entities.items() if e["type"] == "complaint"})
    for cid in complaints:
        trails.append(build_trail(s, cid, cal["rows"]))

    blasts = []
    # from each overdue / never-calibrated instrument that product is routed through or checked with
    for rec in cal["overdue"] + cal["never"]:
        eqs = set(re.findall(r"\bEQ-\d{2}\b", rec["used_for"] + " " + rec["name"]))
        start = rec["due"] or s.as_of - timedelta(days=365)
        if rec in cal["never"]:
            m = re.search(r"since ([A-Za-z]{3}[a-z]* 20\d{2})", rec["notes"])
            start = to_date(m[1], end_of_period=False) if m else start
        b = blast_radius(s, rec["id"], f"{rec['id']} {rec['name']} ({'never calibrated' if rec in cal['never'] else f'overdue since {rec['due']}'})",
                         start, eqs, {rec["id"]}, [ev(rec["file"], rec["loc"], rec["line"], "calibration register")])
        if b["parts"] or b["direct_use"]:
            blasts.append(b)
    # from process conditions seen in trails (out-of-tolerance readings / repeated reports)
    for t in trails:
        bad_logs = [h for h in t["hops"] if h["type"] in ("process_log", "later_signal") and h["status"] == "red"]
        eqs = {h["facts"].get("equipment") for h in t["hops"] if h["type"] == "process_log"} - {None}
        if bad_logs and eqs:
            first = min((date.fromisoformat(h["date"]) for h in bad_logs if h["date"]), default=s.as_of)
            why = [e for h in bad_logs for e in h["evidence"][:3]]
            insts = {c["id"] for c in cal["rows"] if any(eq in c["used_for"] for eq in eqs)}
            blasts.append(blast_radius(s, "-".join(sorted(eqs)) + "-condition",
                                       f"Process condition on {', '.join(sorted(eqs))} (out-of-tolerance / repeated reports, from {first})",
                                       first, eqs, insts, why))
    out = {"as_of": s.as_of.isoformat(), "trails": trails, "blast_radius": blasts}
    (config.OUT_DIR / "trails.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"Trails | {len(trails)} trail(s), {len(blasts)} blast-radius result(s)")
    for t in trails:
        print(f"  {t['id']} job {t['job']} part {t['part']} -> {t['status'].upper()}")
        for h in t["hops"]:
            print(f"     [{h['status']:5s}] {h['type']:13s} {h['title']}")
            for i in h["issues"]:
                print(f"              - {i}")
    for b in blasts:
        print(f"  {b['id']}: {b['source']}")
        print(f"     window {b['window']['from']}..{b['window']['to']}; parts {b['parts']}; "
              f"{len(b['jobs'])} jobs/NCRs; customers {[c['customer'] for c in b['customers']]}")
    return out


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    run()
