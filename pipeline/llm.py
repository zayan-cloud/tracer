"""All AI calls go through here, via the Backboard API (https://docs.backboard.io).

- Cached by file content hash: re-runs never pay twice for the same file.
- Tokens and cost logged per call (out/cache/usage.jsonl) and summed per run.
- No key -> every function returns None and the pipeline carries on with rules only.
- Privacy: files classified sensitive/junk are registered with `block()`; any attempt
  to send one raises before a request is built.
- Data control: Backboard keeps threads until deleted, so each call runs in a fresh
  thread with memory and web search off, and the thread is deleted right after.
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

from . import config

LLM_CACHE = config.CACHE_DIR / "llm"
USAGE_LOG = config.CACHE_DIR / "usage.jsonl"
PROMPT_VERSION = "v1"
TIMEOUT = 180

_blocked_hashes: set[str] = set()
_run_usage = {"calls": 0, "cache_hits": 0, "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0,
              "threads_deleted": 0, "thread_delete_failures": 0}
_price_cache: dict[str, tuple[float, float] | None] = {}


class BackboardError(RuntimeError):
    pass


def block(sha256: str) -> None:
    """Register a file hash that must never be sent to an LLM."""
    _blocked_hashes.add(sha256)


def assert_allowed(sha256: str) -> None:
    if sha256 in _blocked_hashes:
        raise PermissionError("privacy: this file is excluded from LLM processing")


def run_usage() -> dict:
    return dict(_run_usage)


# ------------------------------------------------------------------ HTTP

def _headers() -> dict:
    return {"X-API-Key": config.api_key(), "User-Agent": "tracer-pipeline"}


def _request(method: str, path: str, **kw):
    import requests

    url = config.BACKBOARD_BASE.rstrip("/") + path
    for attempt in range(4):
        try:
            r = requests.request(method, url, headers=_headers(), timeout=TIMEOUT, **kw)
        except requests.RequestException as e:
            if attempt == 3:
                raise BackboardError(f"connection error: {e}") from e
            time.sleep(2 ** attempt)
            continue
        if r.status_code == 429 or r.status_code >= 500:
            if attempt == 3:
                raise BackboardError(f"HTTP {r.status_code}: {r.text[:300]}")
            time.sleep(int(r.headers.get("retry-after", 2 ** (attempt + 1))))
            continue
        if r.status_code >= 400:
            raise BackboardError(f"HTTP {r.status_code}: {r.text[:300]}")
        return r
    raise BackboardError("unreachable")


def list_models(**filters) -> list[dict]:
    """GET /models, e.g. list_models(model_type='llm', supports_vision='true')."""
    params = {"limit": 500, **filters}
    return _request("GET", "/models", params=params).json().get("models", [])


def _price(provider: str, model: str) -> tuple[float, float] | None:
    """USD per 1M (input, output) tokens from Backboard's catalogue, looked up once."""
    key = f"{provider}/{model}"
    if key not in _price_cache:
        try:
            m = _request("GET", f"/models/{model}").json()
            pin, pout = m.get("input_cost_per_1m_tokens"), m.get("output_cost_per_1m_tokens")
            _price_cache[key] = (float(pin), float(pout)) if pin is not None and pout is not None else None
        except (BackboardError, ValueError, TypeError):
            _price_cache[key] = None
    return _price_cache[key]


def _delete_thread(thread_id: str | None) -> None:
    if not thread_id:
        return
    try:
        _request("DELETE", f"/threads/{thread_id}")
        _run_usage["threads_deleted"] += 1
    except BackboardError as e:
        _run_usage["thread_delete_failures"] += 1
        print(f"    ! could not delete Backboard thread {thread_id}: {e}")


def send_message(content: str, *, provider: str, model: str, system: str, purpose: str, source: str,
                 file_path: Path | None = None, media_type: str | None = None, keep_thread: bool = False) -> dict:
    """One message in a fresh thread. Returns the parsed response plus our own usage numbers."""
    form = {"content": content, "system_prompt": system, "llm_provider": provider, "model_name": model,
            "stream": "false", "memory": "off", "web_search": "off"}
    if file_path is not None:
        with open(file_path, "rb") as fh:
            files = [("files", (file_path.name, fh.read(), media_type or "application/octet-stream"))]
        r = _request("POST", "/threads/messages", data=form, files=files)
    else:
        r = _request("POST", "/threads/messages", data=form)
    resp = r.json()
    if not keep_thread:
        _delete_thread(resp.get("thread_id"))
        # Attachments are indexed as documents; deleting the thread normally removes them,
        # but make sure (404 = already gone).
        for att in resp.get("attachments") or []:
            _delete_document(att.get("document_id"))
    _log_usage(provider, model, purpose, source, resp)
    status = (resp.get("status") or "").upper()
    if status and status != "COMPLETED":
        reason = (resp.get("content") or "").strip().replace("\n", " ")[:300]
        raise BackboardError(f"run status {status}: {reason}" if reason else f"run status {status}")
    return resp


def _delete_document(document_id: str | None) -> None:
    if not document_id:
        return
    try:
        _request("DELETE", f"/documents/{document_id}")
    except BackboardError as e:
        if "HTTP 404" not in str(e):
            print(f"    ! could not delete Backboard document {document_id}: {e}")


def _log_usage(provider: str, model: str, purpose: str, source: str, resp: dict) -> None:
    inp = int(resp.get("input_tokens") or 0)
    out = int(resp.get("output_tokens") or 0)
    cost = resp.get("cost_usd")
    if cost is None:
        p = _price(provider, model)
        cost = inp / 1e6 * p[0] + out / 1e6 * p[1] if p else None
    _run_usage["calls"] += 1
    _run_usage["input_tokens"] += inp
    _run_usage["output_tokens"] += out
    _run_usage["cost_usd"] += cost or 0.0
    USAGE_LOG.parent.mkdir(parents=True, exist_ok=True)
    with USAGE_LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "via": "backboard",
                            "model": f"{provider}/{model}", "purpose": purpose, "source": source,
                            "input_tokens": inp, "output_tokens": out,
                            "cost_usd": round(cost, 6) if cost is not None else None}) + "\n")


# ------------------------------------------------------------------ cache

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


# ------------------------------------------------------------------ vision

VISION_SYSTEM = (
    "You transcribe business documents (scans, photos of paper records, labels, screens) for a "
    "quality-system audit. Transcribe exactly what is visible. Never guess or fill in missing values. "
    "If you cannot see an attached image or document, reply exactly: NO_IMAGE_RECEIVED"
)
VISION_PROMPT = """Transcribe everything readable in the attached file.
Rules:
- Keep the original language (do not translate). Keep numbers, dates, IDs and units exactly as written.
- Mark handwriting as [handwritten: ...]. Mark stamps/signatures as [stamp: ...] / [signature: name if legible].
- Mark unreadable parts as [illegible]. Mark blank form fields or empty table cells that matter as [blank].
- Keep table structure with ' | ' between cells, one row per line.
- For a multi-page PDF, start each page with '=== page N ==='.
- If it is a photo of an object (part, sticker, equipment), describe what is shown in one line starting
  'PHOTO:', then transcribe any visible text.
Finish with a last line exactly: LANGUAGE: <en|fr|es|mixed|none>"""


def vision_transcribe(path: Path, sha256: str, media_type: str, source: str, use_cache: bool = True) -> dict | None:
    """Transcribe an image or image-only PDF. Returns {"text", "language", "model"} or None."""
    assert_allowed(sha256)
    key = _cache_key("vision", sha256, config.MODEL_EXTRACT)
    if use_cache:
        hit = _cached(key)
        if hit is not None:
            return hit
    if not config.has_api_key():
        return None
    try:
        resp = send_message(VISION_PROMPT, provider=config.VISION_PROVIDER, model=config.VISION_MODEL,
                            system=VISION_SYSTEM, purpose="vision", source=source,
                            file_path=path, media_type=media_type)
    except BackboardError as e:
        print(f"    ! vision failed for {source}: {e}")
        return None
    text = (resp.get("content") or "").strip()
    # Never cache or use a reply from a model that did not actually see the file.
    if not text or "NO_IMAGE_RECEIVED" in text:
        print(f"    ! vision: model did not receive the image for {source}")
        return None
    lang = "unknown"
    lines = text.rstrip().splitlines()
    if lines and lines[-1].upper().startswith("LANGUAGE:"):
        lang = lines[-1].split(":", 1)[1].strip().lower()
        text = "\n".join(lines[:-1]).rstrip()
    result = {"text": text, "language": lang, "model": config.MODEL_EXTRACT, "via": "backboard",
              "retrieved_files_count": resp.get("retrieved_files_count")}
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
    if not config.has_api_key():
        return None
    prompt = (f"Filename: {filename}\nFirst part of the document:\n---\n{snippet[:2500]}\n---\n"
              f"Pick one category from {categories}. Reply as JSON only: "
              '{"category": "...", "subtype": "short label", "confidence": 0.0-1.0}')
    try:
        resp = send_message(prompt, provider=config.CLASSIFY_PROVIDER, model=config.CLASSIFY_MODEL,
                            system=CLASSIFY_SYSTEM, purpose="classify", source=filename)
    except BackboardError as e:
        print(f"    ! classify failed for {filename}: {e}")
        return None
    text = resp.get("content") or ""
    try:
        start, end = text.find("{"), text.rfind("}")
        result = json.loads(text[start:end + 1])
    except (ValueError, json.JSONDecodeError):
        return None
    if result.get("category") not in categories:
        return None
    _store(key, result)
    return result
