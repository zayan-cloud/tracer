# Tracer: 3-minute demo script

Live site: **https://kdubflow.tech** · Target: **2:55**. The spoken lines total 363 words (about
2:25 at a calm 150 words a minute), which leaves about 30 seconds for clicks, typing your name, and pauses.

## Before you record

- Use a **fresh browser window** (or a private window) at desktop width (about 1280 px), so no approvals are
  saved and human-verified readiness starts at **0%**. Otherwise: **Findings** → Approvals log → **Clear all**.
- Leave the **Reviewer** box in the top bar **empty**, so the "Who is reviewing?" dialog appears on camera.
- Open tabs in order: `/`, `/readiness`, `/trails/TRAIL-CC-26-007`, `/equipment`, `/actions`,
  the GitHub README scrolled to **How it works in 4 steps** (the diagram), then `/alerts`.
- Zoom the browser to 110%. Rehearse once with a timer; if you're over 3:00, use the cuts at the bottom.

| # | Part | Time | Words |
|---|---|---|---|
| 1 | Hook: Overview | 0:00 – 0:22 | 56 |
| 2 | Live approval: 5.2 Quality policy | 0:22 – 0:42 | 32 + typing your name |
| 3 | Trail: job J-26-0412 | 0:42 – 1:20 | 86 |
| 4 | Equipment priorities | 1:20 – 1:42 | 46 |
| 5 | Action plan + CAR-26-011 draft approval | 1:42 – 2:10 | 49 + opening the draft |
| 6 | Architecture and trade-offs | 2:10 – 2:32 | 54 (about 22 s) |
| 7 | Alerts and close | 2:32 – 2:55 | 40 |

---

## 1. Hook: Overview (0:00 – 0:22)

**Click:** nothing. Start on the Overview; move the mouse to the first **Top findings** row ("Register says a
certificate is on file for AV-CAL-006, but none exists"), then to **Rule-based estimate 44.6%** vs **Human-verified 0%**.

**Say:**
> "Getting ready for ISO 9001, a small manufacturer's documents say the right things, but often they aren't
> true. Tracer read 172 of the 193 files here, scans and photos included, and checked their claims against the real
> records. The register says this certificate is on file. It isn't. 45 findings, and none counts until a person
> approves it."

## 2. Live approval: Readiness, 5.2 Quality policy (0:22 – 0:42)

**Click:** **Readiness** → green tile **5.2 Quality policy** → leave the dropdown on **Met** → **Confirm** →
type "Teresa Lindgren" → **Save and continue**.

**Say:**
> "The AI never signs off. Clause 5.2 looks met: there's a signed policy. I confirm it, and Tracer logs my name
> and the time."

**Point at:** **Human-verified 0% → 3.6% (1/28 clauses verified)** and the ✓ on the tile.

> "Human-verified readiness only moves when a person decides."

## 3. Trail: job J-26-0412 (0:42 – 1:20)

**Click:** the **Trails** tab (`/trails/TRAIL-CC-26-007`). Click across the chain: **Complaint** →
**Traveller** → **Process log** → **Calibration** → **Later signal**. Then scroll to **Blast radius**.

**Say:**
> "Like an auditor, Tracer follows a customer complaint record by record. Harrowgate found powder coat flaking
> on job J-26-0412. The traveller says it was coated June 19th, with a note: 'oven 185?'. The oven log, read
> from a photo, has no entry that day, and later runs are 14 to 16 degrees cold. The oven's thermocouple was
> overdue for calibration. In September the shift notes say 'running cold again', and nobody raised an NCR. So
> Tracer traces forward: every job through that oven, for two customers."

## 4. Equipment priorities (1:20 – 1:42)

**Click:** **Equipment**. Point at the red card (**8 of 11**), then the timeline. Click the **AV-CAL-008**
row, and point at **How priority is calculated**.

**Say:**
> "8 of 11 instruments can't be trusted today. Red is how long each has been overdue. The ranking is a rule you
> can read: days overdue, used to accept product, linked findings, jobs at risk. The oven thermocouple comes
> first: 332 days overdue, 17 jobs exposed."

## 5. Action plan + CAR-26-011 draft approval (1:42 – 2:10)

**Click:** **Actions**. Point at the **Critical path** (ending "Stage 1 in March"). Open the
**CAR-26-011** draft → point at the red **Problem** box under **Containment** → scroll up → **Approve draft**.

**Say:**
> "Findings become a ranked plan on the company's own timeline, taken from their memo. The customer's corrective
> action is 105 days overdue, so Tracer drafts the reply from the evidence, and warns us: the 'quarantined'
> equipment was still in use. Blanks like root cause are left for a person."

**Point at:** **DRAFT · not approved → approved by Teresa Lindgren**.

## 6. Architecture and trade-offs (2:10 – 2:32)

**Click:** the GitHub README tab, at the **How it works in 4 steps** diagram.

**Say:**
> "Under the hood: a Python pipeline reads, checks and traces on the company's machine. OCR is local, so files
> never leave. Only derived JSON with short quotes reaches the website on Vercel. The trade-off: rules instead
> of a language model. It catches less fuzzy stuff, but every result is repeatable and shows its source."

## 7. Alerts and close (2:32 – 2:55)

**Click:** **Alerts** (shows **16 Red now**) → **Stage 1 (Mar 2027)** (shows **27**). Then the **Overview**
tab, where human-verified now shows **3.6%**.

**Say:**
> "And evidence keeps moving. Sixteen things are red today. By the Stage 1 audit in March, if nothing's fixed,
> twenty-seven. Tracer: ISO 9001 readiness that doesn't believe the paperwork. It checks every claim, and leaves
> every decision to a person."

---

## If you run long or something goes wrong

- **Over 3:00 in rehearsal:** in part 3, skip the September sentence (about 8 s). In part 4, drop the second
  sentence (about 5 s). Keep the approval, the CAR draft and the architecture part: the judges look for those.
- **No name dialog appeared:** a reviewer name was already saved. Carry on, since the approval is still logged.
- **Human-verified didn't start at 0%:** Findings → Approvals log → **Clear all** → **Clear N decisions**, then re-record.
- **CAR draft already approved from a test run:** click **Undo** on the draft page first.
