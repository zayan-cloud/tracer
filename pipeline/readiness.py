"""Floor 2d: readiness map (clauses 4.1-10.3) DERIVED from evidence and findings.

    python -m pipeline.readiness

For each clause: which documents are evidence for it (by type), which findings hit it,
and a status: Met / Partly / Missing. The percentages are rule-based estimates; the
"human-verified" percentage starts at 0 and only rises when a person approves findings
in the website (the site recomputes it from its approvals).

Clause numbers and titles only, plus our own one-line plain-language summaries.
"""
from __future__ import annotations

import json
import re
import sys

from . import config
from .checks import CLAUSES

# Our own plain-language summaries + where evidence for the clause normally lives.
CLAUSE_INFO = {
    "4.1": ("Know the internal and external issues that affect the business.", r"context|swot|issues"),
    "4.2": ("Know who has a stake in quality (customers, regulators) and what they need.", r"interested part|customer requirement"),
    "4.3": ("State what the QMS covers and justify any exclusion.", r"scope|exclu"),
    "4.4": ("Define the processes, their order and how they interact.", r"process map|procedure|QP-"),
    "5.1": ("Top management visibly leads and resources the QMS.", r"management review|policy"),
    "5.2": ("A quality policy exists, is approved and communicated.", r"quality policy"),
    "5.3": ("Roles and authorities for quality are assigned.", r"org chart|organi[sz]ation chart|responsib"),
    "6.1": ("Risks and opportunities are identified, rated and acted on.", r"\brisk"),
    "6.2": ("Measurable quality objectives with plans and tracking.", r"objective"),
    "6.3": ("Changes to the QMS are planned.", r"change"),
    "7.1": ("People, equipment and environment are adequate.", r"equipment list|maintenance"),
    "7.1.5": ("Measuring equipment is calibrated, identified and protected.", r"calibrat"),
    "7.2": ("People are competent, with training records.", r"training|competen|welder|qualif"),
    "7.3": ("People know the policy, objectives and their part in quality.", r"awareness|orientation"),
    "7.4": ("What is communicated, to whom and when.", r"communicat"),
    "7.5": ("Documents are controlled (approved, versioned) and records kept.", r"document control|QP-01|revision"),
    "8.1": ("Operations are planned (routings, criteria).", r"routing|traveller|work order"),
    "8.2": ("Customer requirements are reviewed before accepting orders.", r"quote|purchase order|order ack|contract"),
    "8.3": ("Design is controlled if the company designs products.", r"design"),
    "8.4": ("Suppliers are evaluated, approved and monitored.", r"supplier|vendor|approved supplier"),
    "8.5": ("Production runs under controlled conditions.", r"traveller|log|routing|process"),
    "8.5.2": ("Products can be traced (job, lot, heat).", r"heat|lot|traceab|mill cert|MTR"),
    "8.6": ("Product is released only after required checks.", r"final inspection|release|FAI|first article"),
    "8.7": ("Nonconforming product is identified and handled.", r"\bNCR\b|nonconform"),
    "9.1": ("Performance is measured and analysed.", r"objective|scorecard|kpi|monitor"),
    "9.1.2": ("Customer satisfaction is monitored.", r"scorecard|complaint|customer feedback"),
    "9.2": ("Internal audits are planned and carried out.", r"internal audit"),
    "9.3": ("Top management reviews the QMS and records decisions.", r"management review"),
    "10.1": ("Opportunities for improvement are pursued.", r"improve"),
    "10.2": ("Nonconformities get root cause and corrective action.", r"corrective|\bCAR\b|8D"),
    "10.3": ("The QMS keeps getting better.", r"continual improvement|improvement"),
}
NO_RECORD = re.compile(r"^No record|no status or report|never been|not on the approved|never produced", re.I)


def run():
    inv = json.loads((config.OUT_DIR / "inventory.json").read_text(encoding="utf-8"))
    fnd = json.loads((config.OUT_DIR / "findings.json").read_text(encoding="utf-8"))
    readable = [e for e in inv if e["status"] in ("parsed", "parsed_ocr", "parsed_vision")]
    # newest quality manual: its clause sections count as (weak) evidence
    manuals = sorted([e for e in readable if e["category"] == "Manual"], key=lambda e: e.get("version_key") or [0, 0])
    manual_text = ""
    if manuals:
        tf = config.OUT_DIR / "text" / f"{manuals[-1]['sha256'][:16]}.json"
        if tf.exists():
            manual_text = "\n".join(s["text"] for s in json.loads(tf.read_text(encoding="utf-8"))["segments"])
    clauses = []
    for cid, title in CLAUSES.items():
        summary, rx = CLAUSE_INFO.get(cid, ("", r"$^"))
        evid = [e for e in readable if re.search(rx, " ".join([e["name"], e.get("subtype") or "", e.get("title") or ""]), re.I)
                and e["category"] not in ("Email", "Marketing", "OutOfScope", "Manual")]
        in_manual = bool(manual_text and re.search(rf"(^|\n)#*\s*{re.escape(cid)}\s+[A-Z]", manual_text))
        hits = [f for f in fnd["findings"] if any(c["id"] == cid for c in f["clauses"])]
        sup = [v for v in fnd.get("verified_claims", []) if any(c["id"] == cid for c in v["clauses"])]
        majors = [f for f in hits if f["severity"] == "major"]
        if not evid and not sup and in_manual and not majors:
            status, why = "Partly", f"Only described in the draft manual ({manuals[-1]['name']}); no records yet."
        elif not evid and not sup and not in_manual:
            status, why = "Missing", "No documents of the expected kind were found."
        elif any(NO_RECORD.search(f["title"]) or f["verdict"] == "contradicted" for f in majors) or len(majors) >= 3:
            status, why = "Missing", "Major gaps: required records are absent or the evidence contradicts the claims."
        elif hits:
            status, why = "Partly", f"Evidence exists, but {len(hits)} open finding(s) ({len(majors)} major)."
        else:
            status, why = "Met", "Evidence found and no open findings (rule-based estimate; confirm by sampling)."
        ev_list = [{"path": e["path"], "category": e["category"], "subtype": e.get("subtype")} for e in evid[:12]]
        if in_manual:
            ev_list.insert(0, {"path": manuals[-1]["path"], "category": "Manual", "subtype": f"draft section {cid}"})
        clauses.append({"id": cid, "title": title, "summary": summary, "status": status, "why": why,
                        "evidence": ev_list,
                        "evidence_count": len(evid), "findings": [f["id"] for f in hits],
                        "supported": [v["id"] for v in sup], "human_status": None, "verified": False})
    score = {"Met": 1.0, "Partly": 0.5, "Missing": 0.0}
    top = [c for c in clauses if c["id"].count(".") <= 1]
    ai = round(100 * sum(score[c["status"]] for c in top) / len(top), 1)
    out = {"as_of": config.AS_OF.isoformat(), "ai_estimated_pct": ai, "human_verified_pct": 0.0,
           "method": "Met=1, Partly=0.5, Missing=0 averaged over clauses 4.1-10.3. Rule-based estimate only; a quality "
                     "professional must confirm each clause.", "clauses": clauses}
    (config.OUT_DIR / "readiness.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    from collections import Counter
    print(f"Readiness | rule-based estimate {ai}% | human-verified 0% | {dict(Counter(c['status'] for c in clauses))}")
    for c in clauses:
        print(f"  {c['id']:6s} {c['status']:8s} {c['title'][:50]:50s} findings={len(c['findings'])} evidence={c['evidence_count']}")
    return out


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    run()
