"""Gap-to-action: a prioritized fix plan from the findings, plus evidence-filled DRAFTS.

    python -m pipeline.actions

Rules only, no AI. Every sentence in a draft is either
  - a fact copied from a record (with source file, location and a short quote),
  - a proposal derived from a finding's recommended action (marked "proposed"), or
  - a blank the company must fill in (marked "to complete").
Drafts stay status DRAFT until a person approves them; even then the finding stays open until
there is evidence the action was done. Writes out/actions.json.
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter

from . import config
from .store import Store, ev

SEV_POINTS = {"major": 10, "minor": 3, "observation": 1}
CUSTOMER_POINTS = 10
MISSING_CLAUSE_POINTS = 5
METHOD = (
    f"Priority = {SEV_POINTS['major']} per major finding + {SEV_POINTS['minor']} per minor + "
    f"{SEV_POINTS['observation']} per observation + {CUSTOMER_POINTS} if a customer record is part of the evidence "
    f"(a customer is waiting) + {MISSING_CLAUSE_POINTS} per ISO clause in the workstream that is currently Missing. "
    "Owner roles are suggestions; dates come from the company's own plan where it gives one."
)

# Workstreams group findings by the check that raised them. Titles and suggested roles are ours.
WORKSTREAMS = [
    ("calibration", "Calibration: calibrate or withdraw overdue instruments, start a recall system",
     ["calibration", "containment"], "Quality Coordinator", ["calibrat"]),
    ("capa", "Corrective actions and customer complaints",
     ["corrective_action", "deadlines", "ncr"], "Quality Coordinator with Operations", ["car-", "cc-", "corrective"]),
    ("internal_audit", "Internal audits: run the planned audit programme",
     ["internal_audit"], "Quality Coordinator plus a trained internal auditor", ["internal audit"]),
    ("management_review", "Management review and quality objectives",
     ["management_review", "objectives"], "Top management", ["management review"]),
    ("suppliers", "Suppliers: approved list, certificates and re-evaluations",
     ["suppliers"], "Purchasing", []),
    ("training", "Training and welder qualifications",
     ["training"], "Production supervisor", []),
    ("doc_control", "Document control: manual status, missing procedures, uncontrolled copies",
     ["doc_control", "import_doc_control"], "Quality Coordinator", []),
    ("scope", "Scope: decide whether the design (8.3) exclusion still holds",
     ["exclusions"], "Top management", ["design exclusion"]),
]
STOP = set("""the and for with from that this were was are not have has been into over under past their there
records record found finding findings overdue absence incomplete multiple active without
evidence objective available demonstrate conducted formal review quality system""".split())


def load(name: str):
    return json.loads((config.OUT_DIR / name).read_text(encoding="utf-8"))


def ev_from(e: dict) -> dict:
    return ev(e["source_file"], e["loc"], e["quote"], e.get("role", ""), e.get("confidence", 0.95))


def first_ev(f: dict, n: int = 2) -> list[dict]:
    out = [c for c in (f.get("claims") or []) if c][:1] + [e for e in f.get("evidence_against", []) if e.get("loc") != "search"]
    return [ev_from(e) for e in out[:n]]


# ---------------------------------------------------------------- company plan (critical path)
def company_plan(s: Store) -> dict | None:
    """Find the company's own dated plan to certification in its project documents (quoted, not invented)."""
    hits = s.find_segments(r"\bmy plan is\b|\bplan is:")
    trx = r"Stage 1[^.]{0,40}(proposed|planned|scheduled)[^.]{0,30}(20\d\d)"
    target = s.find_segments(trx)
    if not hits:
        return None
    path, seg = hits[0]
    text = re.sub(r"\s+", " ", seg["text"]).strip()
    body = re.split(r"plan is:?", text, maxsplit=1, flags=re.I)[-1]
    steps = [x.strip(" .") for x in re.split(r";", body.split(". ")[0]) if x.strip(" .")]
    rest = body.split(". ", 1)[1] if ". " in body else ""
    return {
        "source": ev(path, seg["loc"], text, "company plan"),
        "target": target_ev(target[0], trx) if target else None,
        "steps": [{"text": t, "n": i + 1} for i, t in enumerate(steps)],
        "fallback": rest.strip() or None,
    }


def target_ev(hit, rx) -> dict:
    path, seg = hit
    t = re.sub(r"\s+", " ", seg["text"])
    m = re.search(rx, t, re.I)
    b = t.find(")", m.end())
    return ev(path, seg["loc"], t[m.start(): b + 1 if 0 <= b - m.end() < 20 else m.end()], "registrar timing")


def step_for(ws_keys: list[str], plan: dict | None) -> int | None:
    if not plan:
        return None
    for st in plan["steps"]:
        if any(k in st["text"].lower() for k in ws_keys):
            return st["n"]
    return None


# ---------------------------------------------------------------- plan
def build_plan(findings, readiness, plan) -> list[dict]:
    clause_status = {c["id"]: c["status"] for c in readiness["clauses"]}
    by_check: dict[str, list[dict]] = {}
    for f in findings:
        by_check.setdefault(f["check"], []).append(f)
    out, used = [], set()
    defs = list(WORKSTREAMS)
    leftover = [c for c in by_check if not any(c in d[2] for d in defs)]
    if leftover:
        defs.append(("other", "Other findings", leftover, "Quality Coordinator", []))
    for key, title, checks, role, plan_keys in defs:
        fs = [f for c in checks for f in by_check.get(c, []) if f["id"] not in used]
        if not fs:
            continue
        used.update(f["id"] for f in fs)
        sev = Counter(f["severity"] for f in fs)
        customer = [f["id"] for f in fs if any((e.get("source_file") or "").startswith("02_Sales/")
                                               for e in f.get("evidence_against", []) + [c for c in f.get("claims") or [] if c])]
        clauses = sorted({c["id"] for f in fs for c in f["clauses"]}, key=lambda x: [int(p) for p in x.split(".")])
        missing = [c for c in clauses if clause_status.get(c) == "Missing"]
        parts = {
            "findings": sum(SEV_POINTS.get(f["severity"], 0) for f in fs),
            "customer": CUSTOMER_POINTS if customer else 0,
            "missing_clauses": MISSING_CLAUSE_POINTS * len(missing),
        }
        ids = sorted({m for f in fs for m in re.findall(r"\b(?:CAR|CC|NCR)-\d{2}-\d{3}\b", f["title"])})
        step = step_for(plan_keys, plan)
        out.append({
            "id": key, "title": title, "open_items": ids, "suggested_owner": role,
            "severity": dict(sev), "clauses": clauses, "missing_clauses": missing, "customer_findings": customer,
            "score": sum(parts.values()), "score_parts": parts,
            "plan_step": step, "when": plan["steps"][step - 1]["text"] if step else "Before Stage 1",
            "items": [{"id": f["id"], "title": f["title"], "severity": f["severity"],
                       "action": f.get("recommended_action") or "Decide the fix and record it.",
                       "clauses": [c["id"] for c in f["clauses"]]} for f in
                      sorted(fs, key=lambda f: (-SEV_POINTS.get(f["severity"], 0), f["id"]))],
            "status": "proposed", "verified": False,
        })
    out.sort(key=lambda w: (-w["score"], w["id"]))
    for i, w in enumerate(out):
        w["rank"] = i + 1
    return out


# ---------------------------------------------------------------- draft helpers
def fact(text, evidence):
    return {"kind": "fact", "text": text, "evidence": evidence}


def proposal(text, evidence=None, findings=None):
    return {"kind": "proposal", "text": text, "evidence": evidence or [], "findings": findings or []}


def todo(text):
    return {"kind": "todo", "text": text, "evidence": []}


def warning(text, evidence=None, findings=None):
    return {"kind": "warning", "text": text, "evidence": evidence or [], "findings": findings or []}


def keywords(text: str) -> set[str]:
    return {w[:7] for w in re.findall(r"[a-z]{5,}", text.lower().replace("-", " ").replace("_", " ")) if w not in STOP}


def related(text: str, findings: list[dict], min_hits: int = 1) -> list[dict]:
    kw = keywords(text)
    scored = []
    for f in findings:
        hits = kw & keywords(f["title"] + " " + f["check"].replace("_", " "))
        if len(hits) >= min_hits:
            scored.append((len(hits), f))
    return [f for _, f in sorted(scored, key=lambda x: (-x[0], x[1]["id"]))]


def join_issues(xs) -> str:
    return "; ".join(x.rstrip(". ") for x in xs) + "."


def dedupe(xs):
    seen, out = set(), []
    for x in xs:
        if x and x not in seen:
            seen.add(x)
            out.append(x)
    return out


# ---------------------------------------------------------------- CAR response draft
def draft_car(car: str, s: Store, findings, trails, equipment) -> dict | None:
    car_findings = [f for f in findings if car in f["title"]]
    docs = [e["source_file"] for f in car_findings for e in f.get("evidence_against", []) + [c for c in f.get("claims") or [] if c]
            if car in e["source_file"] and e["source_file"] in s.by_path]
    if not docs:
        return None
    doc = docs[0]
    segs = s.segments(doc)
    fields = []
    for sg in segs:
        m = re.match(r"^([A-Za-z /]+?)\s*\|\s*(.+)$", sg["text"])
        if m and sg["loc"].startswith("table"):
            fields.append([m.group(1).strip(), m.group(2).strip(), ev(doc, sg["loc"], sg["text"], "CAR form")])
    items = [(sg, re.match(r"^(F\d+):\s*(.+)$", sg["text"])) for sg in segs]
    items = [(sg, m) for sg, m in items if m]
    containment = [sg for sg in segs if re.match(r"(?i)containment", sg["text"])]

    # the auditor's own wording for each item, from a report that cites this CAR
    report_detail: dict[str, dict] = {}
    for path, sg in s.find_segments(re.escape(car)):
        if path == doc or not path.lower().endswith(".pdf"):
            continue
        full = re.sub(r"\s+", " ", " ".join(x["text"] for x in s.segments(path)))
        for m in re.finditer(r"(F\d+)\s*\((Major|Minor)\)\s*[—-]\s*(.+?)(?=F\d+\s*\((?:Major|Minor)\)|\(See Table|---|$)", full):
            loc = next((x["loc"] for x in s.segments(path) if m.group(1) + " (" in x["text"]), "p.1")
            report_detail.setdefault(m.group(1), {"grade": m.group(2), "ev": ev(path, loc, m.group(0), "auditor's finding")})
        if report_detail:
            break

    corr = sorted(s.find_segments(re.escape(car), [p for p in s.docs if p.lower().endswith(".eml")]),
                  key=lambda x: str(s.doc_date(x[0]) or ""), reverse=True)
    status_lines = [ev(p, sg["loc"], sg["text"], "customer correspondence") for p, sg in corr
                    if re.search(r"conditional|still open|due", sg["text"], re.I) and not sg["text"].startswith(">")][:2]

    header = fields + ([["Customer status", status_lines[0]["quote"], status_lines[0]]] if status_lines else [])
    sections = []
    overdue = [f for f in car_findings if "past its due date" in f["title"]]
    intro = [warning(f["title"] + ". " + f["explanation"], first_ev(f, 3), [f["id"]]) for f in overdue]
    intro.append(todo("Confirm the reply goes to the customer's supplier quality contact named in the correspondence, signed by the CAR owner."))
    sections.append({"heading": "Status", "blocks": intro})

    cont_blocks = []
    for sg in containment:
        cont_blocks.append(fact("Containment recorded on the CAR form:", [ev(doc, sg["loc"], sg["text"], "CAR form")]))
    contradicted = [f for f in findings if f["check"] == "containment" and any(doc == (c or {}).get("source_file") for c in f.get("claims") or [])]
    for f in contradicted:
        cont_blocks.append(warning("Do not send this containment statement as written: later records contradict it. " + f["explanation"],
                                   first_ev(f, 4), [f["id"]]))
    if not cont_blocks:
        cont_blocks.append(todo("Describe the containment actually taken, with dates and names."))
    cont_blocks.append(todo("Record what was really contained: which instruments were tagged and withdrawn, by whom, on what date."))
    sections.append({"heading": "Containment", "blocks": cont_blocks})

    top_instruments = [i for i in equipment.get("instruments", []) if i.get("rank") and i["rank"] <= 5]
    for sg, m in items:
        fid, title = m.group(1), m.group(2)
        det = report_detail.get(fid)
        blocks = [fact(f"Auditor's finding{f' ({det['grade']})' if det else ''}:",
                       [det["ev"]] if det else [ev(doc, sg["loc"], sg["text"], "CAR form")])]
        rel = [f for f in related(title + " " + (det["ev"]["quote"] if det else ""), findings) if f["id"] not in {x["id"] for x in car_findings}][:4]
        hops = [h for t in trails.get("trails", []) for h in t["hops"]
                if h["type"] in ("process_log",) and keywords(title) & keywords(h["title"] + " " + " ".join(h["issues"]))]
        if rel:
            blocks.append(fact("What the records show today (Tracer findings):",
                               [e for f in rel[:3] for e in first_ev(f, 1)]))
            for f in rel:
                blocks[-1].setdefault("findings", []).append(f["id"])
        for h in hops[:1]:
            blocks.append(fact("What the records show today: " + join_issues(h["issues"][:3]), [ev_from(e) for e in h["evidence"][:2]]))
        blocks.append(todo("Root cause: state why this happened (for example a 5-why). Tracer does not decide the cause."))
        acts = dedupe([f.get("recommended_action") for f in rel])
        if "calibrat" in title.lower() and top_instruments:
            acts.append("Fix instruments in this order (Tracer priority rule): " +
                        ", ".join(f"{i['id']} {i['name']}" for i in top_instruments) + ".")
        for h in hops[:1]:
            acts.append("Add a sign-off on every log entry (date, load, setpoint, actual, initials) and a weekly review of the log.")
        for a in acts or ["Decide the corrective action and record it."]:
            blocks.append(proposal(a, findings=[f["id"] for f in rel]))
        blocks.append(todo("Effectiveness check: how and when you will confirm the action worked (for example re-audit the same records in 60 days)."))
        sections.append({"heading": f"{fid}: {title}", "blocks": blocks})

    return {
        "id": f"DRAFT-{car}", "kind": "car_response", "ref": car,
        "title": f"{car}: corrective action response (draft)",
        "purpose": "Reply to the customer's corrective action request, item by item.",
        "header": header, "sections": sections,
        "related_findings": sorted({f["id"] for f in car_findings} | {i for sec in sections for b in sec["blocks"] for i in b.get("findings", [])}),
        "status": "DRAFT", "verified": False,
    }


# ---------------------------------------------------------------- 8D draft
def draft_8d(trail: dict, findings, trails_all) -> dict:
    cid = trail["start"]["id"]
    hops = {h["type"]: h for h in trail["hops"]}
    cf = [f for f in findings if cid in f["title"]]
    header = [["Complaint", cid, None], ["Job", trail.get("job") or "not identified", None], ["Part", trail.get("part") or "–", None]]
    if "ncr" in hops:
        header.append(["NCR", hops["ncr"]["title"].replace("NCR ", ""), ev_from(hops["ncr"]["evidence"][0])])
    req = [f for f in cf if "8D" in f["title"]]
    for f in req:
        header.append(["Customer deadline", f["title"].split(" by ")[-1].split(" was")[0], first_ev(f, 1)[0] if first_ev(f, 1) else None])

    S = []
    S.append({"heading": "D1 Team", "blocks": [todo("Name the team: a lead, someone from production (powder coat), quality, and the person who signs off.")]})
    c = hops.get("complaint")
    d2 = [fact("What the customer reported:", [ev_from(e) for e in (c["evidence"] if c else [])][:3])]
    if "ncr" in hops:
        d2.append(fact("Internal NCR:", [ev_from(e) for e in hops["ncr"]["evidence"][:1]]))
    d2.append(todo("Confirm quantity affected, how the defect was detected, and the customer's part and lot numbers."))
    S.append({"heading": "D2 Problem description", "blocks": d2})

    d3 = []
    ack = [e for e in (c["evidence"] if c else []) if re.search(r"containment", e["quote"], re.I)]
    if ack:
        d3.append(fact("Containment promised in the correspondence:", [ev_from(e) for e in ack[:2]]))
    d3.append(warning("No record of containment results was found in the data room (what was sorted, quarantined or reworked)."))
    eq = set((trail.get("equipment") or {}).values())
    at_risk = [b for b in trails_all.get("blast_radius", []) if any(x in b["source"] for x in eq)]
    for b in at_risk[:1]:
        jobs = sorted({j["job"] for j in b["jobs"] if j.get("job")})
        cust = sorted({x["customer"] for x in b["customers"]})
        d3.append(proposal(f"Extend containment beyond this lot: {b['source']} affects {len(jobs)} job(s) with dated records"
                           f"{' for ' + ', '.join(cust) if cust else ''}: {', '.join(jobs[:8])}{'…' if len(jobs) > 8 else ''}.",
                           [ev_from(j["evidence"]) for j in b["jobs"][:2]]))
    S.append({"heading": "D3 Containment", "blocks": d3})

    d4 = [warning("Possible causes from the records. Not confirmed: the team must verify each one.")]
    for t in ("traveller", "process_log", "calibration", "later_signal"):
        h = hops.get(t)
        if h and h["issues"]:
            d4.append(fact(join_issues(h["issues"][:3]), [ev_from(e) for e in h["evidence"][:2]]))
    inv = hops.get("investigation")
    if inv and inv["issues"]:
        d4.append(warning("Gaps in the current investigation: " + join_issues(inv["issues"]), [ev_from(e) for e in inv["evidence"][:3]]))
    d4.append(todo("Root cause (occurrence) and why it was not detected (escape): to be decided by the team."))
    S.append({"heading": "D4 Root cause", "blocks": d4})

    cal = hops.get("calibration")
    inst = re.findall(r"\bAV-CAL-\d{3}\b", cal["title"]) if cal else []
    rel = [f for f in findings if any(i in f["title"] + f["explanation"] for i in inst) or cid in f["title"]]
    acts = dedupe([f.get("recommended_action") for f in rel])
    S.append({"heading": "D5 Chosen corrective actions", "blocks":
              [proposal(a, findings=[f["id"] for f in rel if f.get("recommended_action") == a]) for a in acts] +
              [todo("Pick the actions that address the confirmed root cause, with an owner and a date for each.")]})
    S.append({"heading": "D6 Implement and verify", "blocks": [todo("Record when each action was done and the evidence it worked (for example oven profile runs within tolerance, cure test results).")]})
    S.append({"heading": "D7 Prevent recurrence", "blocks": [
        proposal("Raise an NCR whenever the same condition is seen again; the records show it was noticed later without one.",
                 [ev_from(e) for e in hops["later_signal"]["evidence"][:1]] if "later_signal" in hops else []),
        proposal("Put process-monitoring instruments on the calibration recall list so an overdue instrument cannot stay in use."),
        todo("Update the procedure / control plan and train the people affected.")]})
    S.append({"heading": "D8 Close and recognise the team", "blocks": [todo("Only a person can close this 8D, after D6 shows the actions worked and the customer accepts it.")]})
    return {
        "id": f"DRAFT-8D-{cid}", "kind": "8d", "ref": cid,
        "title": f"8D report for complaint {cid} (draft)",
        "purpose": "Eight-discipline problem-solving report requested by the customer.",
        "header": header, "sections": S,
        "related_findings": sorted({f["id"] for f in cf} | {i for sec in S for b in sec["blocks"] for i in b.get("findings", [])}),
        "status": "DRAFT", "verified": False,
    }


# ---------------------------------------------------------------- verbatim filter
def norm(t: str) -> str:
    return re.sub(r"\s+", " ", t or "").strip()


def keep_verbatim(drafts: list[dict], s: Store) -> int:
    """Drafts show only quotes found word for word in the source file (check-written summaries are dropped)."""
    cache: dict[str, str] = {}
    dropped = 0

    def full(path):
        if path not in cache:
            segs = s.segments(path) if path in s.by_path else []
            cache[path] = norm(" ".join(x["text"] for x in segs))
        return cache[path]

    for d in drafts:
        for sec in d["sections"]:
            for b in sec["blocks"]:
                ok = [e for e in b["evidence"] if norm(e["quote"].rstrip("…")) in full(e["source_file"])]
                dropped += len(b["evidence"]) - len(ok)
                b["evidence"] = ok
            sec["blocks"] = [b for b in sec["blocks"] if b["kind"] != "fact" or b["evidence"]]
        for h in d["header"]:
            if h[2] and norm(h[2]["quote"].rstrip("…")) not in full(h[2]["source_file"]):
                h[2] = None
                dropped += 1
    return dropped


# ---------------------------------------------------------------- main
def run():
    s = Store()
    F = load("findings.json")
    findings = F["findings"]
    readiness = load("readiness.json")
    trails = load("trails.json")
    equipment = load("equipment.json") if (config.OUT_DIR / "equipment.json").exists() else {}
    plan = company_plan(s)
    workstreams = build_plan(findings, readiness, plan)

    drafts = []
    # CAR responses: every CAR that a major corrective-action finding says is open or overdue
    cars = dedupe([m for f in findings if f["check"] == "corrective_action" and f["severity"] == "major"
                   for m in re.findall(r"\bCAR-\d{2}-\d{3}\b", f["title"])])
    for car in cars:
        d = draft_car(car, s, findings, trails, equipment)
        if d:
            drafts.append(d)
    # 8D: every complaint trail where the customer asked for an 8D that does not exist
    for t in trails.get("trails", []):
        if t["start"]["type"] == "complaint" and any(t["start"]["id"] in f["title"] and "8D" in f["title"] for f in findings):
            drafts.append(draft_8d(t, findings, trails))

    dropped = keep_verbatim(drafts, s)
    out = {"as_of": F["as_of"], "method": METHOD, "plan": plan, "workstreams": workstreams, "drafts": drafts,
           "generated_by": "rules (pipeline/actions.py), no AI"}
    (config.OUT_DIR / "actions.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"actions: {len(workstreams)} workstreams, {len(drafts)} drafts ({', '.join(d['ref'] for d in drafts)}); "
          f"{dropped} non-verbatim quote(s) left out of drafts")
    for w in workstreams:
        print(f"  #{w['rank']} {w['score']:>3}  {w['title'][:60]}  -> {w['when'][:50]}")


if __name__ == "__main__":
    sys.exit(run())
