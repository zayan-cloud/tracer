"""Record the ~2:50 demo video of the live site with Playwright (system Chrome, headless).

    .venv/Scripts/python.exe scripts/record_demo.py [--url https://kdubflow.tech]

Fresh browser context (approvals start at 0%), 1920x1080 video at ~110% zoom, a visible cursor dot,
smooth scrolling and a subtle red outline on whatever is being discussed. Each shot starts at a fixed
time; the script holds until then so the video follows the shot list. Writes:
  video/raw/*.webm      the Playwright recording
  video/timing.json     when each shot actually started (seconds into the trimmed video) + trim offset
"""
from __future__ import annotations

import argparse
import json
import shutil
import time
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "video"
ZOOM = 1.1
VIDEO = {"width": 1920, "height": 1080}
VIEW = dict(VIDEO)   # page content is zoomed 110% with CSS; the cursor dot sits outside the zoom

SHOTS = [  # (start second, name)
    (0, "overview"), (15, "how_it_works"), (40, "finding"), (60, "trail"), (85, "equipment"),
    (105, "actions"), (130, "readiness"), (150, "alerts"), (165, "outro"),
]
END = 175

INIT = r"""
(() => {
  const css = `
    #demo-cursor { position: fixed; z-index: 2147483647; width: 22px; height: 22px; margin: -11px 0 0 -11px;
      border-radius: 50%; background: rgba(23,23,23,.78); border: 3px solid #fff; box-shadow: 0 1px 6px rgba(0,0,0,.35);
      pointer-events: none; transition: left .7s cubic-bezier(.4,0,.2,1), top .7s cubic-bezier(.4,0,.2,1), transform .15s; }
    #demo-cursor.down { transform: scale(.7); }
    .demo-hl { outline: 3px solid rgba(220,38,38,.85) !important; outline-offset: 5px !important; border-radius: 8px;
      transition: outline-color .4s ease; }
    html { scroll-behavior: auto !important; }
    nextjs-portal { display: none !important; }`;
  const add = () => {
    if (!document.getElementById('demo-style')) {
      const s = document.createElement('style'); s.id = 'demo-style'; s.textContent = css; document.head.appendChild(s);
    }
    if (document.body && document.body.style.zoom !== '1.1') document.body.style.zoom = '1.1';
    if (!document.getElementById('demo-cursor')) {
      const d = document.createElement('div'); d.id = 'demo-cursor';
      const p = JSON.parse(sessionStorage.getItem('demoCursor') || '[960, 600]');
      d.style.left = p[0] + 'px'; d.style.top = p[1] + 'px'; document.documentElement.appendChild(d);
    }
  };
  const boot = () => { add(); new MutationObserver(add).observe(document.body, { childList: true }); };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot); else boot();
  window.__scrollTo = (y, ms) => new Promise((res) => {
    const y0 = window.scrollY, max = document.documentElement.scrollHeight - innerHeight;
    const y1 = Math.max(0, Math.min(max, y)), t0 = performance.now();
    const ease = (t) => t < .5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
    const step = (now) => { const t = Math.min(1, (now - t0) / ms); window.scrollTo(0, y0 + (y1 - y0) * ease(t));
      t < 1 ? requestAnimationFrame(step) : res(); };
    requestAnimationFrame(step);
  });
})();
"""


class Demo:
    def __init__(self, page: Page, url: str):
        self.p, self.url = page, url.rstrip("/")
        self.t0 = time.monotonic()
        self.offset = 0.0
        self.marks: list[dict] = []

    # ---- timing
    def now(self) -> float:
        return time.monotonic() - self.t0 - self.offset

    def start(self, second: int, name: str):
        late = self.now() - second
        if late < 0:
            time.sleep(-late)
        self.marks.append({"shot": name, "planned": second, "actual": round(self.now(), 2)})
        print(f"[{self.now():6.2f}s] {name}" + (f"  (late by {late:.1f}s)" if late > 0.3 else ""))

    def hold(self, s: float):
        time.sleep(s)

    # ---- helpers
    def el(self, selector: str):
        loc = self.p.locator(selector).first
        loc.wait_for(state="visible", timeout=15000)
        return loc

    def scroll_to(self, selector: str, ms: int = 1400, margin: int = 110):
        self.el(selector).evaluate("(e, [ms, m]) => window.__scrollTo(e.getBoundingClientRect().top + scrollY - m, ms)", [ms, margin])
        self.hold(0.2)

    def scroll_y(self, y: int, ms: int = 1400):
        self.p.evaluate("([y, ms]) => window.__scrollTo(y, ms)", [y, ms])
        self.hold(0.2)

    def highlight(self, selector: str):
        self.el(selector).evaluate("e => e.classList.add('demo-hl')")

    def unhighlight(self):
        self.p.evaluate("() => document.querySelectorAll('.demo-hl').forEach(e => e.classList.remove('demo-hl'))")

    def _dot(self, x: float, y: float, steps: int = 8, hold: float = 0.7):
        self.p.evaluate("([x, y]) => { const d = document.getElementById('demo-cursor'); if (d) { d.style.left = x + 'px'; "
                        "d.style.top = y + 'px'; } sessionStorage.setItem('demoCursor', JSON.stringify([x, y])); }", [x, y])
        self.p.mouse.move(x, y, steps=steps)
        self.hold(hold)

    def _box(self, selector: str):
        loc = self.el(selector)
        loc.evaluate("e => { const r = e.getBoundingClientRect(); if (r.right > innerWidth || r.left < 0 || r.bottom > innerHeight || r.top < 0) "
                     "e.scrollIntoView({block: 'nearest', inline: 'nearest'}); }")
        return loc.bounding_box()

    def cursor_to(self, selector: str, below: bool = False):
        """Point at an element from just outside it (left edge, or below), so the dot never covers what is shown."""
        b = self._box(selector)
        if below:
            self._dot(b["x"] + b["width"] / 2, b["y"] + b["height"] + 18)
        else:
            self._dot(max(14, b["x"] - 20), b["y"] + min(b["height"] / 2, 28))

    def click(self, selector: str, settle: float = 1.0):
        b = self._box(selector)
        x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
        self._dot(x, y)
        self.p.evaluate("() => document.getElementById('demo-cursor')?.classList.add('down')")
        self.p.mouse.click(x, y)
        self.p.evaluate("() => document.getElementById('demo-cursor')?.classList.remove('down')")
        self.hold(0.25)
        self._dot(x + b["width"] / 2 + 26, y + 30, steps=3, hold=0)   # step aside so the result is visible
        self.hold(max(0, settle - 0.25))

    def show(self, selector: str, secs: float, scroll: bool = True, margin: int = 110):
        """Scroll to an element, outline it in red, move the cursor near it, hold, remove the outline."""
        if scroll:
            self.scroll_to(selector, margin=margin)
        self.highlight(selector)
        self.hold(secs)
        self.unhighlight()


def run(url: str):
    raw = OUT / "raw"
    shutil.rmtree(raw, ignore_errors=True)
    raw.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        ctx = browser.new_context(viewport=VIEW, device_scale_factor=1, record_video_dir=str(raw),
                                  record_video_size=VIDEO, locale="en-CA", timezone_id="America/Toronto")
        ctx.add_init_script(INIT)
        page = ctx.new_page()
        d = Demo(page, url)
        page.goto(d.url + "/", wait_until="networkidle")
        d.el("h1")
        d.hold(0.8)
        d.offset = time.monotonic() - d.t0          # trim everything before the overview is on screen
        main = "main"

        # 0:00 Overview top: headline + 4 stat cards
        d.start(0, "overview")
        d.hold(1.5)
        d.show("main section:first-of-type", 4.5, scroll=False)
        d.show("main section:nth-of-type(2)", 6.5, scroll=False)

        # 0:15 How it works + Data room coverage
        d.start(15, "how_it_works")
        d.scroll_to("xpath=//h2[normalize-space()='Data room coverage']/ancestor::div[contains(@class,'rounded-lg')][1]", ms=2200, margin=200)
        cov = "xpath=//h2[normalize-space()='Data room coverage']/ancestor::div[contains(@class,'rounded-lg')][1]"
        d.highlight(cov); d.cursor_to(cov); d.hold(7); d.unhighlight()
        d.scroll_to("xpath=//h2[normalize-space()='How it works']/parent::section", ms=2000, margin=160)
        d.show("xpath=//h2[normalize-space()='How it works']/parent::section", 9, scroll=False)

        # 0:40 Findings -> F-007
        d.start(40, "finding")
        d.scroll_y(0, ms=900)
        d.click("header nav a[href='/findings']", settle=1.5)
        d.click("input[aria-label='Search']", settle=0.3)
        page.keyboard.type("F-007", delay=110)
        d.hold(1.0)
        card = "xpath=//*[@id='F-007']/parent::div"
        d.scroll_to(card, ms=1200, margin=90)
        d.highlight(card); d.hold(2.8); d.unhighlight()
        left = "xpath=//*[@id='F-007']/parent::div//div[contains(@class,'bg-sky-50')]"
        right = "xpath=//*[@id='F-007']/parent::div//div[contains(@class,'bg-red-50')]"
        d.cursor_to(left); d.show(left, 3.5, scroll=False)
        d.cursor_to(right); d.show(right, 3.4, scroll=False)

        # 1:00 Trails -> job J-26-0412, walk the chain, stop on the oven log, then blast radius
        d.start(60, "trail")
        d.scroll_y(0, ms=700)
        d.click("header nav a[href='/trails']", settle=1.2)
        d.click("a[href='/trails/TRAIL-CC-26-007']", settle=1.6)
        hops = page.locator("main ol li button")
        n = hops.count()
        for i in range(n):
            sel = f"xpath=(//main//ol/li/button)[{i + 1}]"
            d.click(sel, settle=0.35)
        oven = "xpath=//main//ol/li/button[.//span[normalize-space()='Process log']]"
        d.click(oven, settle=0.4)
        d.highlight(oven); d.hold(1.0)
        detail = "xpath=//main//ol/ancestor::div[contains(@class,'space-y-3')][1]/div[contains(@class,'rounded-lg')][last()]"
        d.highlight(detail); d.hold(2.6); d.unhighlight()
        blast = "xpath=//h2[contains(normalize-space(),'Blast radius')]/parent::section"
        d.scroll_to(blast, ms=1800, margin=90)
        d.highlight(blast); d.hold(3.0); d.unhighlight()

        # 1:25 Equipment: donut -> timeline -> ranking, highlight #1
        d.start(85, "equipment")
        d.scroll_y(0, ms=700)
        d.click("header nav a[href='/equipment']", settle=1.2)
        donut = "xpath=//h2[normalize-space()='Status']/parent::div"
        d.show(donut, 3.2, scroll=False)
        tl = "xpath=//h2[normalize-space()='Calibration timeline']/ancestor::div[contains(@class,'rounded-lg')][1]"
        d.scroll_to(tl, ms=1500, margin=90)
        d.highlight(tl); d.hold(4); d.unhighlight()
        first = "xpath=//h2[contains(normalize-space(),'Fix first')]/parent::div//ol/li[1]"
        d.scroll_to("xpath=//h2[contains(normalize-space(),'Fix first')]", ms=1500, margin=100)
        d.cursor_to(first); d.show(first, 4, scroll=False)

        # 1:45 Actions: critical path -> CAR-26-011 draft, DRAFT badge, quarantined warning -> Approve
        d.start(105, "actions")
        d.scroll_y(0, ms=700)
        d.click("header nav a[href='/actions']", settle=1.2)
        cp = "xpath=//h2[normalize-space()='Critical path to certification']/parent::div"
        d.show(cp, 3.0, scroll=False)
        d.click("a[href='/actions/DRAFT-CAR-26-011']", settle=1.6)
        badge = "xpath=//main//span[contains(normalize-space(),'DRAFT · not approved')]"
        d.cursor_to(badge); d.show(badge, 1.8, scroll=False)
        warn = "xpath=//main//p[contains(.,'Do not send this containment statement')]/ancestor::div[contains(@class,'border')][1]"
        d.scroll_to(warn, ms=1600, margin=200)
        d.highlight(warn); d.hold(3.6); d.unhighlight()
        d.scroll_y(0, ms=1000)
        d.click("xpath=//button[normalize-space()='Approve draft']", settle=0.8)
        d.click("[role=dialog] input", settle=0.2)
        page.keyboard.type("Zayan", delay=130)
        d.hold(0.4)
        d.click("xpath=//button[normalize-space()='Save and continue']", settle=0.8)
        ok = "xpath=//main//span[contains(normalize-space(),'approved by Zayan')]"
        d.show(ok, 2.0, scroll=False)

        # 2:10 Readiness: heatmap -> 5.2 -> Confirm, hold on human-verified
        d.start(130, "readiness")
        d.click("header nav a[href='/readiness']", settle=1.2)
        grid = "xpath=//main//div[contains(@class,'space-y-3')][1]"
        d.show(grid, 2.5, scroll=False)
        d.click("xpath=//main//button[starts-with(normalize-space(),'5.2')]", settle=1.2)
        d.click("xpath=//button[normalize-space()='Confirm']", settle=0.4)
        hv = "xpath=//main//span[normalize-space()='Human-verified']/parent::div"
        d.cursor_to(hv, below=True); d.show(hv, 5, scroll=False)

        # 2:30 Alerts: red-now count, then +90 days
        d.start(150, "alerts")
        d.click("header nav a[href='/alerts']", settle=1.2)
        rn = "xpath=//main//a[@href='#red']"
        d.cursor_to(rn); d.show(rn, 3.5, scroll=False)
        d.click("xpath=//button[normalize-space()='+90 days']", settle=0.6)
        d.show("xpath=//main//a[@href='#red']/parent::div", 4.5, scroll=False)

        # 2:45 Back to Overview top, hold
        d.start(165, "outro")
        d.click("header nav a[href='/']", settle=0.6)
        d.scroll_y(0, ms=300)
        d.start(END, "end")
        video = page.video
        ctx.close()
        browser.close()
        src = Path(video.path())
    (OUT / "timing.json").write_text(json.dumps({"trim_start": round(d.offset, 2), "shots": d.marks}, indent=1))
    print("raw video:", src, "trim:", round(d.offset, 2))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="https://kdubflow.tech")
    run(ap.parse_args().url)
