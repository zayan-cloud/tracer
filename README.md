# Tracer

**An ISO 9001:2015 readiness tool that doesn't believe the paperwork.**
K-Dub Hacks 2026 · Track B "Audit-Ready, Faster" · Demo on fictitious data (Avonbrook Precision Works (Example) Inc.)

Tracer crawls a small manufacturer's files exactly as they are, turns every statement a document makes
about the quality system into a **claim**, and checks each claim against primary evidence
(certificates, logs, travellers, emails, photos). Every claim comes out **supported**, **contradicted**
or **unverifiable**, with both sources side by side. It walks job trails and blast radius the way an
auditor does, and **a human approves every finding**. The AI never signs off.

> Status: Milestone 1, step 1 (project setup). Sections marked *TODO* are filled in as the build progresses.

## How it works (3 floors)

```
  data room (stays local)          derived JSON (short quotes only)        website
 ┌──────────────────────┐        ┌──────────────────────────────┐       ┌─────────────────┐
 │ Floor 1: Crawler     │        │ Floor 2: Engine              │       │ Floor 3: Web    │
 │ pipeline/ingest.py   │ ─────▶ │ extract.py  facts + claims   │ ────▶ │ Next.js on      │
 │ hash, classify,      │        │ checks.py   supported /      │       │ Vercel, reads   │
 │ parse, doc control,  │        │             contradicted /   │       │ web/data/*.json │
 │ privacy skip         │        │             unverifiable     │       │ human approves  │
 │                      │        │ trails.py   trails + blast   │       │ each finding    │
 └──────────────────────┘        └──────────────────────────────┘       └─────────────────┘
```

*TODO: proper architecture diagram.*

## Trust and data control

- The raw data room stays on the company's machine and is never committed (`data/` is gitignored).
  Scans and photos are read with local OCR (RapidOCR), so by default nothing leaves the machine.
  Optionally (`TRACER_VISION_ENGINE=backboard`) they go one at a time to a vision model through Backboard,
  each in a fresh thread with memory and web search off, deleted right after the call.
- OCR keeps a confidence score per line; low-confidence text is marked `[?]`, and photos with no legible
  text are listed for a person to review instead of being guessed at.
- Every value keeps `source_file`, page/sheet/row, a short exact quote (plus English translation if French),
  a confidence score and `verified=false` until a human approves it.
- Sensitive files (e.g. an HR contact export) and obvious junk are listed as skipped with a reason and are
  never indexed or sent to an LLM.
- Deterministic Python rules wherever possible; an LLM (via Backboard) only for fuzzy comparisons, reading scans and
  photos, and translation.
- ISO 9001 is referenced by clause number and title only, with our own plain-language summaries.

## Run it (Windows PowerShell)

```powershell
.\scripts\setup.ps1     # one time: Python venv + packages, creates .env
.\scripts\ingest.ps1    # Floor 1: crawl data/ -> out/inventory.json, out/doc_control.json
.\scripts\engine.ps1    # Floor 2: claims, checks, trails -> out/*.json (copied to web/data)
.\scripts\test.ps1      # tests, including the planted-trap assertions
.\scripts\web.ps1       # Floor 3: http://localhost:3000
```

Put the data room in `data/Avonbrook/` and the manifest at `data/Avonbrook_file_list.csv`.
Set `BACKBOARD_API_KEY` in `.env` (AI calls go through Backboard; see `.env.example`). Set `TRACER_AS_OF` to change "today" (default 2026-11-28).

## Repo layout

| Path | What |
|---|---|
| `pipeline/` | Floors 1 and 2 (Python 3.11+) |
| `tests/` | pytest; `test_traps.py` checks the planted issues are caught |
| `out/` | Derived JSON (committed); `out/cache/` is local only |
| `web/` | Floor 3 website (Next.js) |
| `scripts/` | PowerShell entry points |

## What we'd build next

*TODO*
