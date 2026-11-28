# Tracer — project notes for Claude Code

Read this at the start of every session.

## Who I am
Zayan, solo first-year Waterloo CS/BBA student at K-Dub Hacks 2026 (Track 3 "Audit-Ready, Faster"). I know Java and Python; I'm new to web dev, Git and GitHub. Explain what you're doing in plain words, commit to Git after each step with a clear message, and keep the app runnable at every commit.

## Deadlines
- Judges' preview: Saturday Nov 28, 1:00 PM ET. A live Vercel site with the fundamentals must be up by noon.
- Final submission: Sunday Nov 29, 3:00 PM ET (repo + README with architecture diagram, live site with demo login if needed, 2-3 min YouTube video, "What we'd build next").

## The product
Tracer: an ISO 9001:2015 readiness tool that doesn't believe the paperwork. It crawls the company's messy files as they are, turns every statement a document makes about the quality system into a claim, checks claims against primary evidence (supported / contradicted / unverifiable, both sources side by side), walks job trails and blast radius like an auditor, and requires a human to approve every finding. Full spec is in PROMPT_1.md and PROMPT_2.md.

## Hard rules (always)
- `data/` holds the Avonbrook dataset. NEVER commit it (it must not be redistributed). Only derived JSON with short quotes is committed.
- Never reproduce ISO standard text: clause numbers and titles plus our own plain-language summaries only.
- Every value keeps source_file, page/sheet/row, a short exact quote (+ English translation if French), confidence, and verified=false until a human approves.
- The AI never signs off. No "certify" button.
- `data/Avonbrook/99_Misc/HR_export_contacts_DO_NOT_SHARE.xlsx` and obvious junk files are classified and listed as skipped, but never indexed and never sent to an LLM.
- Never invent evidence. If a file won't parse, log it and move on.
- The ground-truth traps in PROMPT_1.md are for tests only. Never hard-code them into the checks.
- API keys live in `.env` only; never commit or print them.

## Data
- `data/Avonbrook/` — 193 files (PDF, scans, photos, DOCX, XLSX, CSV, EML, ICS, EDI, TXT; some French).
- `data/Avonbrook_file_list.csv` — path, bytes, sha256 for every file (stands in for the data room manifest).
- Read `data/Avonbrook/KDubHacks2026_Manufacturing_AI_Participant_FAQ.pdf` and `data/Avonbrook/KDub_ShivaTiwari_Intro_Presentation.pdf` first.
- Treat "today" as a configurable as_of date, default 2026-11-28.
