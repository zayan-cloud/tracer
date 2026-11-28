"""Local OCR for scans and photos (RapidOCR on onnxruntime). Nothing leaves the machine.

- Images are read directly; scanned PDFs have their embedded page image(s) pulled out.
- Text boxes are straightened (phone photos are often slightly tilted) and grouped into
  rows, so a table row like "Powder coat | 06/19 | KB | oven 185?" stays on one line.
- Every line keeps its OCR confidence. Lines below LOW_CONF are marked "[?]" so a human
  checks them. OCR cannot tell handwriting from print: anything important must be
  confirmed against the original by a person (verified=false until then).
- Results are cached by file hash in out/cache/ocr (local only).
"""
from __future__ import annotations

import io
import json
import logging
import statistics
from pathlib import Path

from . import config

OCR_CACHE = config.CACHE_DIR / "ocr"
ENGINE_NAME = "rapidocr"
OCR_VERSION = "v1"
LOW_CONF = 0.80

_engine = None


def available() -> bool:
    try:
        import rapidocr  # noqa: F401
        return True
    except ImportError:
        return False


def _get_engine():
    global _engine
    if _engine is None:
        logging.getLogger("RapidOCR").setLevel(logging.WARNING)
        from rapidocr import RapidOCR

        _engine = RapidOCR()
        logging.getLogger("RapidOCR").setLevel(logging.WARNING)
    return _engine


def _rows(boxes, txts, scores) -> list[dict]:
    """Deskew, then group boxes into rows (top to bottom), cells left to right."""
    items = []
    slopes = []
    for b, t, s in zip(boxes, txts, scores):
        b = [[float(p[0]), float(p[1])] for p in b]
        (x0, y0), (x1, y1) = b[0], b[1]
        if x1 - x0 > 40:
            slopes.append((y1 - y0) / (x1 - x0))
        cx = sum(p[0] for p in b) / 4
        cy = sum(p[1] for p in b) / 4
        h = abs(b[3][1] - b[0][1]) or 10
        items.append({"cx": cx, "cy": cy, "h": h, "x0": min(p[0] for p in b), "text": t.strip(), "score": float(s)})
    slope = float(statistics.median(slopes)) if slopes else 0.0
    for it in items:
        it["y"] = it["cy"] - slope * it["cx"]       # rotate into a level frame
    items.sort(key=lambda it: it["y"])
    med_h = statistics.median([it["h"] for it in items]) if items else 10
    rows: list[list[dict]] = []
    for it in items:
        if rows and abs(it["y"] - statistics.mean(r["y"] for r in rows[-1])) <= 0.55 * med_h:
            rows[-1].append(it)
        else:
            rows.append([it])
    out = []
    for r in rows:
        r.sort(key=lambda it: it["x0"])
        cells = [(it["text"] + (" [?]" if it["score"] < LOW_CONF else "")) for it in r if it["text"]]
        if cells:
            out.append({"text": " | ".join(cells), "min_conf": round(min(it["score"] for it in r), 3)})
    return out, slope


def _ocr_image_bytes(data: bytes) -> tuple[list[dict], float]:
    # Pass the encoded file bytes: the engine decodes them itself in the channel order it
    # was trained on. (Handing it an RGB array loses coloured text such as letterheads
    # and blue handwriting.)
    res = _get_engine()(data)
    if res is None or not getattr(res, "txts", None):
        return [], 0.0
    return _rows(res.boxes, res.txts, res.scores)


def _page_images(path: Path) -> list[tuple[int, bytes]]:
    from pypdf import PdfReader

    logging.getLogger("pypdf").setLevel(logging.ERROR)
    out = []
    for i, page in enumerate(PdfReader(str(path)).pages, start=1):
        try:
            imgs = list(page.images)
        except Exception:
            imgs = []
        if imgs:
            big = max(imgs, key=lambda im: im.image.size[0] * im.image.size[1])
            buf = io.BytesIO()
            big.image.convert("RGB").save(buf, format="PNG")
            out.append((i, buf.getvalue()))
    return out


def ocr_file(path: Path, sha256: str) -> dict | None:
    """Returns {"text", "lines": [{"loc","text","min_conf"}], "mean_conf", "low_conf_lines", "engine"}."""
    key = OCR_CACHE / f"{sha256[:24]}_{OCR_VERSION}.json"
    if key.exists():
        return json.loads(key.read_text(encoding="utf-8"))
    if not available():
        return None
    ext = path.suffix.lower()
    pages = _page_images(path) if ext == ".pdf" else [(None, path.read_bytes())]
    if not pages:
        return None
    lines, confs, slopes = [], [], []
    for pno, data in pages:
        rows, slope = _ocr_image_bytes(data)
        slopes.append(slope)
        for n, r in enumerate(rows, start=1):
            loc = f"p.{pno} row {n} (ocr)" if pno else f"row {n} (ocr)"
            lines.append({"loc": loc, "text": r["text"], "min_conf": r["min_conf"]})
            confs.append(r["min_conf"])
    result = {
        "text": "\n".join(l["text"] for l in lines),
        "lines": lines,
        "mean_conf": round(statistics.mean(confs), 3) if confs else 0.0,
        "low_conf_lines": sum(c < LOW_CONF for c in confs),
        "skew_deg": round(statistics.mean(slopes) * 57.3, 2) if slopes else 0.0,
        "engine": ENGINE_NAME,
    }
    OCR_CACHE.mkdir(parents=True, exist_ok=True)
    key.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return result
