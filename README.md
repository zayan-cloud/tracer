# Tracer

**ISO 9001 readiness that doesn't believe the paperwork.**

**Live demo: [kdubflow.tech](https://kdubflow.tech)** (no login needed) · K-Dub Hacks 2026 · Track 3 "Audit-Ready, Faster"
Demo data: Avonbrook Precision Works (Example) Inc., a fictitious 193-file data room.

![Overview](docs/screenshots/after/overview-desktop.png)

## In 60 seconds

A small manufacturer getting ready for ISO 9001 has the documents an auditor asks for: a quality manual, a
calibration register, a supplier list, CARs. The trouble is that those documents say things that aren't true.
The register says a certificate is on file and it isn't. The CAR says the equipment was quarantined, and the
next inspection report shows it still in use. Today a consultant finds this by hand, and getting certified
costs a small shop roughly US$6k–25k all-in.

Tracer reads every file in the data room as it is (PDFs, scans, phone photos, spreadsheets, emails, some in
French). It turns each statement a document makes into a **claim** and checks it against the primary record.
Each claim comes out **supported** or **contradicted**, with both quotes side by side. Like an auditor, it
follows a customer complaint record by record, then works out the blast radius. It turns the gaps into a
ranked plan and drafts the overdue customer responses from the evidence. **A person approves every finding;
Tracer never certifies.**

On the Avonbrook data it finds **45 findings (24 major)** and **8 claims that check out**. It also follows
complaint CC-26-007 to the step where the trail breaks: the oven log is missing for the day the parts were
coated, and the oven's thermocouple was overdue for calibration.

## How it works in 4 steps

1. **Read.** Every file is hashed against the manifest, classified, and parsed with the right extractor. Scans
   and photos go through local OCR. Each piece of text keeps its file, page/sheet/row, and confidence.
   Private files (an HR contact export) are listed as skipped and never read.
2. **Check.** Statements become claims (for example "certificate on file", "quarantined", "approved",
   "calibrated", counts and deadlines). 13 deterministic checks test them against registers, logs,
   certificates, travellers and emails. Version chains and FINAL-vs-DRAFT conflicts come from the crawl itself.
3. **Trace.** Each customer complaint is followed through NCR → traveller → process log → calibration →
   investigation → later reports. Each bad instrument or process condition is traced forward to the jobs,
   parts and customers it touched.
4. **Approve and act.** Every finding is *proposed*. A reviewer approves, edits or rejects it, and the
   human-verified readiness number moves only then. Findings become a ranked action plan on the company's own
   timeline. Alerts show what turns red in the next 30/60/90 days.

```mermaid
flowchart LR
  subgraph local["Company machine (data never leaves)"]
    D[("Data room<br/>193 files")] --> I["1 · Read<br/>ingest.py<br/>hash · classify · parse · local OCR<br/>privacy skip · doc control"]
    I --> E["2 · Check<br/>extract.py → claims<br/>checks.py → findings"]
    E --> T["3 · Trace<br/>trails.py<br/>complaint trails + blast radius"]
    T --> P["readiness.py · equipment.py<br/>actions.py · alerts.py"]
  end
  P -->|"derived JSON only<br/>(quotes ≤ 200 chars)"| W["4 · Approve and act<br/>Next.js site on Vercel<br/>kdubflow.tech"]
  W --> H(["Reviewer approves / edits / rejects<br/>saved in browser · export/import JSON"])
```

## What's on the site

| Page | What it shows |

| **Overview** | Readiness (rule-based estimate vs human-verified), one example of each kind of problem, the complaint trail, equipment status |
| **Findings** | Each finding with the claim and the evidence side by side; Approve / Edit / Reject; approvals log with export/import |
| **Readiness** | ISO 9001 clauses 4–10 as Met / Partly / Missing, with why; a person can confirm each clause |
| **Trails** | Complaint CC-26-007 followed record by record; blast radius of each overdue instrument and the cold oven |
| **Equipment** | Calibration status donut, timeline (most overdue first), and a rule-based "fix first" ranking |
| **Actions** | Ranked workstreams on Avonbrook's own plan to Stage 1, plus DRAFT CAR-26-011 response and 8D for CC-26-007 |
| **Alerts** | Pick any date: what is red, and what turns red in 30/60/90 days |
| **Documents** | All 193 files: how each was read, version chains, duplicates, missing procedures |

## How human approval works

- Every finding, draft and readiness score starts as **proposed / DRAFT** with `verified=false`.
- The first decision asks for the reviewer's name. Each decision is logged with who, when, and before → after.
- **Human-verified readiness** counts a clause only when all its findings are reviewed or a person confirms it.
  It starts at 0% and rises as the reviewer works, separate from the 44.6% rule-based estimate.
- Drafts (CAR response, 8D) separate what is **quoted from a file**, what is **proposed**, what is a
  **problem to fix first**, and what a **person must complete**. Approving a draft does not close the
  finding: that needs evidence the action was done.
- Decisions are saved in the browser and survive a reload. **Export JSON** / **Import JSON** keeps a copy or
  moves them to another computer (imports merge; the newest decision wins).

## Trust and data control

- The raw data room stays local and is never committed (`data/` is gitignored). The website only gets derived
  JSON with short quotes.
- Scans and photos are read with **local OCR** (RapidOCR), so nothing leaves the machine. Low-confidence OCR
  lines are marked `[?]`. Photos with no legible text are listed for a person instead of guessed at.
- Every value keeps `source_file`, location, a short exact quote (plus a glossary translation if French,
  marked "needs human check"), a confidence score and `verified=false`.
- **Rules, not a language model**, produce every finding, priority and draft, so the same input gives the same
  output, and every rule is shown on the page. Draft text only quotes records word for word; a test checks
  each quote against the source file.
- ISO 9001 is referenced by clause number and title only, with our own plain-language summaries.
- The planted test traps are used only in `tests/test_traps.py`, never in the checks.

## Models and services used

| What | Used for | Where it runs |
|---|---|---|
| **RapidOCR** (PP-OCR models in ONNX format, run with onnxruntime) | Reading the 28 scans and phone photos (travellers, oven log, certificates, inspection reports) | Locally, on CPU. The models ship inside the pip package, so no image leaves the machine |
| pypdf, python-docx, openpyxl, icalendar, Pillow | Reading PDFs, Word, Excel, calendar invites and photo metadata | Locally |
| **Next.js 16** + **Tailwind CSS 4** | The website (statically pre-rendered from the derived JSON) | Built on Vercel |
| **Vercel** | Hosting [kdubflow.tech](https://kdubflow.tech) | Vercel (serves static pages; no server-side data processing) |
| Browser `localStorage` | Saving reviewer decisions (with JSON export/import) | The reviewer's browser |

**No language model at runtime.** Every finding, claim check, trail, readiness score, priority, alert and
draft (CAR response, 8D) comes from deterministic Python rules in `pipeline/`. The same input always gives the
same output, and the rules are shown on the pages. The code keeps an optional, **off-by-default** path
(`TRACER_VISION_ENGINE=backboard` in `pipeline/llm.py`) to send scans to a vision model through Backboard.
The submitted results don't use it.

**Development:** built with **Claude Code** (Anthropic's coding agent, running Claude Opus 5.5) as a pair
programmer: code, tests, UI work and documentation, with the author reviewing each step and committing it.

## Run it locally (Windows PowerShell)

The live site needs nothing installed. To rebuild from the raw data:

```powershell
.\scripts\setup.ps1     # one time: Python 3.13 venv + packages, creates .env
.\scripts\ingest.ps1    # step 1: crawl data/ -> out/inventory.json, doc_control.json, coverage.json
.\scripts\engine.ps1    # steps 2-4: claims, checks, trails, readiness, equipment, actions, alerts -> web/data
.\scripts\test.ps1      # 61 tests, including the planted-trap assertions
.\scripts\web.ps1       # website at http://localhost:3000
```

Put the data room in `data/Avonbrook/` and the manifest at `data/Avonbrook_file_list.csv`. Set `TRACER_AS_OF`
in `.env` to change "today" (default 2026-11-28). No API key is needed; OCR is local by default.

| Path | What |
|---|---|
| `pipeline/` | Python: ingest, OCR, extract, checks, trails, readiness, equipment, actions, alerts |
| `tests/` | pytest (61 tests); `test_traps.py` checks planted issues are caught |
| `out/` | Derived JSON; `out/text/` and `out/cache/` stay local |
| `web/` | Next.js 16 + Tailwind site; reads `web/data/*.json`; deployed on Vercel |
| `docs/screenshots/` | Before/after screenshots of the UI |

## Honest limitations

- **Fictional data.** Built and tested on one fictitious company. The rules are general (they read column
  headers and document wording, not Avonbrook names), but a real data room will contain cases they miss.
- **Local OCR.** RapidOCR reads 28 scans and photos; 13 photos had no legible text and are left for a person,
  and 6 OCR lines are low-confidence. Handwriting is the weak spot.
- **Approvals are saved per browser** unless exported. There is no shared server or sign-in yet, so two
  reviewers on two laptops don't see each other's decisions without export/import.
- **Rules only find what they encode.** About 1,100 claims were extracted; most are counted but not
  checked because no rule covers them yet.
- **French** is translated with a small glossary, marked "needs human check"; it is not a full translation.
- **Readiness % is our own heuristic** (Met 1, Partly 0.5, Missing 0 over 28 clauses), not a prediction of the
  audit result. Priorities and owner roles are suggestions a quality professional should adjust.
- **Alerts assume nothing is fixed** after the data snapshot (28 Nov 2026).

## What we'd build next

1. **Shared approvals with sign-in.** A small database so a team shares one decision log, with a full audit
   trail and roles (reviewer vs approver).
2. **Live connectors.** Read straight from SharePoint / Google Drive and re-crawl only changed files, so alerts
   and readiness stay current without a manual export.
3. **Opt-in AI where rules run out.** Fuzzy comparisons, handwriting, and a mock auditor that asks Stage 1
   questions, each answer citing only existing evidence and still needing human approval.
4. **An MCP server** (`get_readiness`, `list_findings`, `run_trail`, `get_alerts`) so a quality team's own
   assistant can query Tracer.
5. **More drafts and standards.** Management review minutes, risk register, internal audit checklists; reuse
   the same evidence for ISO 14001, 45001, IATF 16949 and AS9100.
