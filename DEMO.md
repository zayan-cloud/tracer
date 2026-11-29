# Tracer: 3-minute demo script

Live site: **https://kdubflow.tech** · Total: about 3:00 (about 430 spoken words at a calm pace).

## Before you record

- Use a **fresh browser window** (or a private window) at desktop width (about 1280 px), so no approvals are
  saved yet and human-verified readiness starts at **0%**. If you've clicked around before, open the
  **Findings** page and use **Clear all** under the Approvals log.
- Leave the **Reviewer** box in the top bar **empty**, so the "Who is reviewing?" dialog appears on camera.
- Open tabs in this order: Overview `/`, `/readiness`, `/trails/TRAIL-CC-26-007`, `/equipment`, `/actions`, `/alerts`.
- Zoom the browser to 110% so the text reads well on video.

---

## 1. The hook: Overview (0:00 – 0:25)

**Click:** nothing yet. Start on the Overview. Then move the mouse over the **Top findings** list, and stop on
"Register says a certificate is on file for AV-CAL-006, but none exists".

**Say:**
> "Small manufacturers getting ready for ISO 9001 have binders full of documents that say the right things.
> The problem is that a lot of it isn't true. Tracer reads every file in the data room, 193 here, including
> scans, phone photos and French certificates. It treats every statement as a claim and checks it against the
> real records. Here the calibration register says a certificate is on file. There isn't one. 45 findings,
> 24 major, and every one is only a proposal until a person approves it."

**Point at:** the two readiness cards: **AI-estimated 44.6%** next to **Human-verified 0%**.

## 2. A live approval: Readiness, 5.2 Quality policy (0:25 – 0:50)

**Click:** **Readiness** tab → the green tile **5.2 Quality policy** → (right panel) leave the dropdown on
**Met** → **Confirm** → type your reviewer name (e.g. "Teresa Lindgren") → **Save and continue**.

**Say:**
> "The AI never signs off. On the readiness map, clause 5.2, quality policy, looks met. There's a signed policy
> on file. But that's the AI's estimate. I check it, confirm it, and Tracer asks who I am, because every decision
> is logged with a name and a time."

**Point at:** the top line changing from **Human-verified 0%** to **3.6% (1/28 clauses verified)**, and the ✓ on the tile.

> "Human-verified readiness only moves when a person decides."

## 3. The auditor trail: job J-26-0412 (0:50 – 1:35)

**Click:** **Trails** tab → **Complaint CC-26-007** card (or go straight to `/trails/TRAIL-CC-26-007`). The
**Process log** step is already selected. Then click across the chain left to right: **Complaint** →
**Traveller** → **Process log** → **Calibration** → **Later signal**.

**Say:**
> "This is what an auditor does: pick a customer complaint and follow it record by record. Harrowgate found
> powder coat flaking on 37 parts from job J-26-0412. The traveller says the parts were coated on June 19th,
> with a handwritten note: 'oven 185?'. The oven log, read from a photo, has no entry for June 19th; it starts
> on the 22nd. Later entries run 14 to 16 degrees below the 200-degree setpoint. And the oven's thermocouple was
> overdue for calibration, so even the logged temperatures can't be trusted. Then, in September, the shift
> notes say the oven is 'running cold again', and nobody raised an NCR."

**Scroll down** to **Blast radius**, the EQ-12 oven condition.

> "Tracer then traces it forward: every job through that oven since June, for two customers. That's the
> exposure the company doesn't know it has."

## 4. Equipment priorities (1:35 – 2:05)

**Click:** **Equipment** tab. Point at the red card ("**8 of 11 instruments cannot be trusted today**"), then
the **calibration timeline**. Click the **AV-CAL-008 Oven thermocouple TC-01** row, then scroll to the
**How priority is calculated** box.

**Say:**
> "7 instruments are past due and one has never been calibrated. The red is how long each one has been
> overdue. Tracer ranks what to fix first with a rule you can read: days overdue, whether it's used to accept
> product, linked findings and jobs at risk. The oven thermocouple is number one: 332 days overdue and 17 jobs
> in its blast radius. There's no AI in this ranking. What the data can't tell us, like how critical each
> measurement is, is listed and left to a person."

## 5. Action plan and approving the CAR-26-011 draft (2:05 – 2:40)

**Click:** **Actions** tab. Point at the **Critical path** (steps 1–5, ending "Stage 1 in March"). Then click
the **CAR-26-011: corrective action response** card → scroll briefly past the red **Problem** box under
**Containment** → scroll back up → **Approve draft**.

**Say:**
> "Findings become a ranked plan, on the company's own timeline: the dates come from the quality
> coordinator's memo, not from us. The customer's corrective action request is 105 days overdue, so Tracer
> drafts the response from the evidence. Facts are quoted from files, fixes are marked as proposals, and the
> blanks, like root cause, are left for a person. And look: it warns us not to send the containment
> statement, because later inspection records show the 'quarantined' equipment still in use."

**Point at:** the badge changing from **DRAFT · not approved** to **approved by Teresa Lindgren**.

> "Approving the draft doesn't close the finding. That still needs evidence the work was done."

## 6. Alerts, and the close (2:40 – 3:00)

**Click:** **Alerts** tab (shows **16 Red now**). Click **+90 days**, then **Stage 1 (Mar 2027)**.

**Say:**
> "Last, the evidence keeps moving. Today 16 things are red. Pick a date, say the Stage 1 audit in March,
> and if nothing's fixed, 27 are red: supplier certificates, calibrations, welder tickets, open NCRs."

**Click:** back to **Overview** (human-verified now shows **3.6%**).

> "Tracer: ISO 9001 readiness that doesn't believe the paperwork. It reads everything, checks every claim, and
> leaves every decision to a person. Thanks."

---

## If something goes wrong on camera

- **No name dialog appeared:** a reviewer name was already saved. Carry on, since the approval still logs it.
- **Human-verified didn't start at 0%:** Findings → Approvals log → **Clear all** → **Clear N decisions**, then re-record.
- **Already approved the CAR draft in a test run:** click **Undo** on the draft page before recording.
- **Running long:** cut the Equipment scroll to the priority box (section 4) to about 15 seconds; keep the trail and the approval.
