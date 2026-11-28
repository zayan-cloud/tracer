"""All Claude calls go through here: cached by content hash, usage and cost logged.

If there is no API key, every function returns None and the pipeline carries on
with deterministic rules only (files are marked "needs vision").

Privacy: callers must never pass a file that was classified as sensitive or junk.
`assert_allowed` enforces that at the last possible moment.
"""
from __future__ import annotations

import base64
import hashlib
import json
import time
from pathlib import Path

from . import config

# USD per million tokens (input, output). Source: Anthropic pricing, Nov 2026.
PRICES = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
}
LLM_CACHE = config.CACHE_DIR / "llm"
USAGE_LOG = config.CACHE_DIR / "usage.jsonl"
PROMPT_VERSION = "v1"

_blocked_hashes: set[str] = set()
_run_usage = {"calls": 0, "cache_hits": 0, "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0}
_client = None


def block(sha256: str) -> None:
    """Register a file hash that must never be sent to an LLM."""
    _blocked_hashes.add(sha256)


def assert_allowed(sha256: str) -> None:
    if sha256 in _blocked_hashes:
        raise PermissionError("privacy: this file is excluded from LLM processing")


def run_usage() -> dict:
    return dict(_run_usage)


def _get_client():
    global _client
    if _client is None and config.has_api_key():
        import anthropic

        _client = anthropic.Anthropic(max_retries=4)
    return _client


def _cache_key(*parts: str) -> str:
    return hashlib.sha256("\x1f".join((PROMPT_VERSION,) + parts).encode()).hexdigest()[:32]


def _cached(key: str):
    f = LLM_CACHE / f"{key}.json"
    if f.exists():
        _run_usage["cache_hits"] += 1
        return json.loads(f.read_text(encoding="utf-8"))
    return None


def _store(key: str, value: dict) -> None:
    LLM_CACHE.mkdir(parents=True, exist_ok=True)
    (LLM_CACHE / f"{key}.json").write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8")


def _log_usage(model: str, purpose: str, source: str, usage) -> None:
    inp = (usage.input_tokens or 0) + (getattr(usage, "cache_read_input_tokens", 0) or 0) \
        + (getattr(usage, "cache_creation_input_tokens", 0) or 0)
    out = usage.output_tokens or 0
    pin, pout = PRICES.get(model, (0, 0))
    cost = inp / 1e6 * pin + out / 1e6 * pout
    _run_usage["calls"] += 1
    _run_usage["input_tokens"] += inp
    _run_usage["output_tokens"] += out
    _run_usage["cost_usd"] += cost
    USAGE_LOG.parent.mkdir(parents=True, exist_ok=True)
    with USAGE_LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "model": model, "purpose": purpose,
                            "source": source, "input_tokens": inp, "output_tokens": out,
                            "cost_usd": round(cost, 6)}) + "\n")


def _text_of(resp) -> str:
    return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text").strip()


def _call(model: str, purpose: str, source: str, content: list, max_tokens: int, system: str) -> str | None:
    client = _get_client()
    if client is None:
        return None
    import anthropic

    kwargs = dict(model=model, max_tokens=max_tokens, system=system,
                  messages=[{"role": "user", "content": content}],
                  output_config={"effort": "low" if model == config.MODEL_CLASSIFY else "medium"})
    try:
        if model == config.MODEL_EXTRACT:
            # Server-side fallback: if a request is declined, the API retries it on a
            # fallback model inside the same call instead of losing the file.
            resp = client.beta.messages.create(betas=["server-side-fallback-2026-07-01"],
                                               fallbacks="default", **kwargs)
        else:
            resp = client.messages.create(**kwargs)
    except anthropic.APIStatusError as e:
        print(f"    ! LLM error ({e.status_code}) for {source}: {e.message}")
        return None
    except anthropic.APIConnectionError:
        print(f"    ! LLM connection error for {source}")
        return None
    _log_usage(model, purpose, source, resp.usage)
    if resp.stop_reason == "refusal":
        print(f"    ! LLM declined {source}")
        return None
    return _text_of(resp)


# ------------------------------------------------------------------ vision

VISION_SYSTEM = (
    "You transcribe business documents (scans, photos of paper records, labels, screens) for a "
    "quality-system audit. Transcribe exactly what is visible. Never guess or fill in missing values."
)
VISION_PROMPT = """Transcribe everything readable in this document.
Rules:
- Keep the original language (do not translate). Keep numbers, dates, IDs and units exactly as written.
- Mark handwriting as [handwritten: ...]. Mark stamps/signatures as [stamp: ...] / [signature: name if legible].
- Mark unreadable parts as [illegible]. Mark blank form fields or empty table cells that matter as [blank].
- Keep table structure with ' | ' between cells, one row per line.
- For a multi-page PDF, start each page with '=== page N ==='.
- If it is a photo of an object (part, sticker, equipment), describe what is shown in one line starting
  'PHOTO:', then transcribe any visible text.
Finish with a last line exactly: LANGUAGE: <en|fr|es|mixed|none>"""


def vision_transcribe(path: Path, sha256: str, media_type: str, source: str) -> dict | None:
    """Transcribe an image or image-only PDF. Returns {"text", "language", "model"} or None."""
    assert_allowed(sha256)
    key = _cache_key("vision", sha256, config.MODEL_EXTRACT)
    hit = _cached(key)
    if hit is not None:
        return hit
    if _get_client() is None:
        return None
    data = base64.standard_b64encode(path.read_bytes()).decode()
    if media_type == "application/pdf":
        block_ = {"type": "document", "source": {"type": "base64", "media_type": media_type, "data": data}}
    else:
        block_ = {"type": "image", "source": {"type": "base64", "media_type": media_type, "data": data}}
    text = _call(config.MODEL_EXTRACT, "vision", source, [block_, {"type": "text", "text": VISION_PROMPT}],
                 max_tokens=8000, system=VISION_SYSTEM)
    if text is None:
        return None
    lang = "unknown"
    lines = text.rstrip().splitlines()
    if lines and lines[-1].upper().startswith("LANGUAGE:"):
        lang = lines[-1].split(":", 1)[1].strip().lower()
        text = "\n".join(lines[:-1]).rstrip()
    result = {"text": text, "language": lang, "model": config.MODEL_EXTRACT}
    _store(key, result)
    return result


# ------------------------------------------------------------------ classification

CLASSIFY_SYSTEM = "You classify company documents for a quality-system audit. Answer with JSON only."


def classify_text(sha256: str, filename: str, snippet: str, categories: list[str]) -> dict | None:
    """Fallback classifier for files the rules could not place. Returns {category, subtype, confidence}."""
    assert_allowed(sha256)
    key = _cache_key("classify", sha256, config.MODEL_CLASSIFY)
    hit = _cached(key)
    if hit is not None:
        return hit
    if _get_client() is None:
        return None
    prompt = (f"Filename: {filename}\nFirst part of the document:\n---\n{snippet[:2500]}\n---\n"
              f"Pick one category from {categories}. Reply as JSON: "
              '{"category": "...", "subtype": "short label", "confidence": 0.0-1.0}')
    text = _call(config.MODEL_CLASSIFY, "classify", filename, [{"type": "text", "text": prompt}],
                 max_tokens=1000, system=CLASSIFY_SYSTEM)
    if not text:
        return None
    try:
        start, end = text.find("{"), text.rfind("}")
        result = json.loads(text[start:end + 1])
    except (ValueError, json.JSONDecodeError):
        return None
    if result.get("category") not in categories:
        return None
    _store(key, result)
    return result
