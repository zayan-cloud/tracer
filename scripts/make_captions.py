"""Write video/script.srt and video/narration.txt from the shot timings of the last recording.

    .venv/Scripts/python.exe scripts/make_captions.py

Narration is DEMO.md's wording, re-ordered and trimmed to fit this shot list (2:45–2:55). Each shot's
lines are split into caption cards of at most ~2 lines, timed in proportion to their word count.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "video"

NARRATION = {
    "overview": "Getting ready for ISO 9001, a small manufacturer's documents say the right things, but often they "
                "aren't true. Tracer reads the files and checks their claims against the real records.",
    "how_it_works": "Tracer read 172 of the 193 files here: PDFs, scans, phone photos, spreadsheets and emails. OCR runs "
                    "locally, so files never leave the company; only short quotes reach this website. The trade-off: "
                    "rules instead of a language model, so every result is repeatable and shows its source.",
    "finding": "Here's a typical finding. The calibration register says a certificate is on file for this torque "
               "wrench. There isn't one. Claim and evidence sit side by side, and nothing counts until a person approves it.",
    "trail": "Like an auditor, Tracer follows a customer complaint record by record. Harrowgate found powder coat "
             "flaking on job J-26-0412. The oven log, read from a photo, has no entry for the day it was coated, and "
             "the oven's thermocouple was overdue for calibration. Then Tracer traces forward: every job through that oven.",
    "equipment": "8 of 11 instruments can't be trusted today. The ranking is a rule you can read: days overdue, used "
                 "to accept product, linked findings, jobs at risk. The oven thermocouple comes first: 332 days overdue.",
    "actions": "Findings become a ranked plan on the company's own timeline. The customer's corrective action is 105 "
               "days overdue, so Tracer drafts the reply from the evidence, and warns us: the 'quarantined' equipment "
               "was still in use. It stays a draft until a person approves it.",
    "readiness": "The AI never signs off. Clause 5.2 looks met: there's a signed quality policy. I confirm it, and "
                 "human-verified readiness moves, only because a person decided.",
    "alerts": "Evidence keeps moving. Sixteen things are red today. Ninety days from now, if nothing's fixed, twenty-seven.",
    "outro": "Tracer: ISO 9001 readiness that doesn't believe the paperwork.",
}
MAX_CHARS = 84      # about two 42-character lines
LEAD_IN, GAP = 0.4, 0.15


def ts(t: float) -> str:
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"


def cards(text: str) -> list[str]:
    out, cur = [], ""
    for sent in re.split(r"(?<=[.:;?])\s+", text):
        for part in ([sent] if len(sent) <= MAX_CHARS else re.split(r"(?<=,)\s+", sent)):
            if cur and len(cur) + 1 + len(part) > MAX_CHARS:
                out.append(cur)
                cur = part
            else:
                cur = f"{cur} {part}".strip()
    return out + ([cur] if cur else [])


def wrap(card: str) -> str:
    if len(card) <= 44:
        return card
    words, best = card.split(), None
    for i in range(1, len(words)):
        a, b = " ".join(words[:i]), " ".join(words[i:])
        score = abs(len(a) - len(b))
        if best is None or score < best[0]:
            best = (score, a + "\n" + b)
    return best[1]


def main():
    timing = json.loads((OUT / "timing.json").read_text())
    starts = {m["shot"]: m["actual"] for m in timing["shots"]}
    order = [m["shot"] for m in timing["shots"] if m["shot"] != "end"]
    end_all = starts.get("end", 175)
    srt, narr, n = [], [], 1
    for i, shot in enumerate(order):
        a = starts[shot] + LEAD_IN
        b = (starts[order[i + 1]] if i + 1 < len(order) else end_all) - 0.6
        cs = cards(NARRATION[shot])
        words = [len(c.split()) for c in cs]
        span = b - a
        t = a
        narr.append(f"[{int(starts[shot]) // 60}:{int(starts[shot]) % 60:02}] {shot.replace('_', ' ')}\n{NARRATION[shot]}\n")
        for c, w in zip(cs, words):
            d = span * w / sum(words)
            srt.append(f"{n}\n{ts(t)} --> {ts(t + d - GAP)}\n{wrap(c)}\n")
            t += d
            n += 1
    (OUT / "script.srt").write_text("\n".join(srt), encoding="utf-8")
    (OUT / "narration.txt").write_text(
        "Voice script for the demo video. Read each block when its time comes up "
        "(about 2.3 words a second).\n\n" + "\n".join(narr), encoding="utf-8")
    print(f"{n - 1} caption cards -> video/script.srt; voice script -> video/narration.txt")


if __name__ == "__main__":
    main()
