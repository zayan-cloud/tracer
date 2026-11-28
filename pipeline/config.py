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

# Models (see PROMPT_1.md). Keys come from .env only.
MODEL_CLASSIFY = "claude-haiku-5-5"
MODEL_EXTRACT = "claude-sonnet-5-5"


def has_api_key() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY"))
