"""Shared settings for every pipeline step.

Everything that could differ between companies or runs lives here, so the
checks themselves stay generic.
"""
from __future__ import annotations

import os
from datetime import date
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:  # pipeline still runs without python-dotenv
    load_dotenv = None

ROOT = Path(__file__).resolve().parent.parent
if load_dotenv:
    load_dotenv(ROOT / ".env")

# Where the company's files live. Stays local; never committed.
DATA_DIR = Path(os.environ.get("TRACER_DATA_DIR", ROOT / "data" / "Avonbrook"))
MANIFEST = Path(os.environ.get("TRACER_MANIFEST", ROOT / "data" / "Avonbrook_file_list.csv"))

# Derived outputs (JSON with short quotes only) and a local-only cache.
OUT_DIR = ROOT / "out"
CACHE_DIR = OUT_DIR / "cache"
WEB_DATA_DIR = ROOT / "web" / "data"

# "Today" for every date check (expiries, overdue items). Configurable.
AS_OF = date.fromisoformat(os.environ.get("TRACER_AS_OF", "2026-11-28"))

# How scans and photos are read: "ocr" = local RapidOCR (default; nothing leaves the
# machine), "backboard" = vision model via Backboard (falls back to OCR on failure).
VISION_ENGINE = os.environ.get("TRACER_VISION_ENGINE", "ocr").strip().lower()

# AI calls go through Backboard (one API, many providers). Key comes from .env only.
BACKBOARD_BASE = os.environ.get("BACKBOARD_BASE_URL", "https://app.backboard.io/api")
# Provider + model for reading scans/photos and for fallback classification.
# Override in .env if Backboard lists a better vision model (GET /models?supports_vision=true).
VISION_PROVIDER = os.environ.get("TRACER_VISION_PROVIDER", "openai")
VISION_MODEL = os.environ.get("TRACER_VISION_MODEL", "gpt-4o")
CLASSIFY_PROVIDER = os.environ.get("TRACER_CLASSIFY_PROVIDER", VISION_PROVIDER)
CLASSIFY_MODEL = os.environ.get("TRACER_CLASSIFY_MODEL", VISION_MODEL)
# Names used in outputs and cache keys.
MODEL_EXTRACT = f"{VISION_PROVIDER}/{VISION_MODEL}"
MODEL_CLASSIFY = f"{CLASSIFY_PROVIDER}/{CLASSIFY_MODEL}"


def api_key() -> str:
    return os.environ.get("BACKBOARD_API_KEY", "").strip()


def has_api_key() -> bool:
    k = api_key()
    return bool(k) and k != "PASTE_KEY_HERE"

# ---- Scope settings (per company; edit for a new data room) ----
# Files matched here are listed as skipped with the reason, never indexed.
EXCLUDE_GLOBS = [
    ("KDub*.pdf", "Hackathon briefing material placed in the data room, not a company record."),
]
# Files dated (in their name) this many years or more before AS_OF are legacy.
LEGACY_YEARS = 5
# A text line found in at least this share of files is boilerplate (e.g. a standard
# footer) and is ignored for language detection and emptiness checks.
BOILERPLATE_SHARE = 0.3
