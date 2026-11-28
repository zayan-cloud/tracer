"""Send ONE image to the configured Backboard vision model and print what comes back.

    python -m pipeline.vision_test [relative/path/in/data/room.jpg]

Use this before a full ingest to prove the model really reads images (handwriting
included). Nothing is cached or written to out/ except the usage log line.
"""
from __future__ import annotations

import hashlib
import sys

from . import config, llm
from .classify import scope_gate

DEFAULT = "06_Quality/Records/Inspection/Traveller_J-26-0412.jpg"
MEDIA = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".pdf": "application/pdf"}


def main(rel: str) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not config.has_api_key():
        print("BACKBOARD_API_KEY is not set in .env")
        return 1
    path = config.DATA_DIR / rel
    if not path.exists():
        print(f"Not found: {path}")
        return 1
    if scope_gate(rel):
        print("Refusing: that file is excluded by the privacy/scope gate.")
        return 1

    print(f"1) Key check + vision models on Backboard ({config.BACKBOARD_BASE})")
    try:
        models = llm.list_models(model_type="llm", supports_vision="true")
    except llm.BackboardError as e:
        print(f"   FAILED: {e}")
        return 1
    names = {m.get("name") for m in models}
    print(f"   key OK; {len(models)} vision-capable LLMs listed")
    print(f"   configured model: {config.VISION_PROVIDER} / {config.VISION_MODEL} -> "
          f"{'listed as vision-capable' if config.VISION_MODEL in names else 'NOT in the vision list'}")
    if config.VISION_MODEL not in names:
        sample = sorted(n for n in names if n and any(s in n for s in ("gpt-4o", "claude", "gemini")))[:12]
        print(f"   some vision-capable options: {sample}")

    print(f"\n2) Sending one file: {rel} ({path.stat().st_size:,} bytes)")
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    res = llm.vision_transcribe(path, sha, MEDIA[path.suffix.lower()], rel, use_cache=False)
    u = llm.run_usage()
    print(f"   tokens: {u['input_tokens']:,} in / {u['output_tokens']:,} out; cost ${u['cost_usd']:.4f}; "
          f"threads deleted: {u['threads_deleted']} (failed: {u['thread_delete_failures']})")
    if not res:
        print("\nRESULT: no usable transcript (see message above). Vision via Backboard is NOT confirmed.")
        return 2
    print(f"   language: {res['language']}; files retrieved via search: {res.get('retrieved_files_count')}")
    print("\n----- transcript -----")
    print(res["text"])
    print("----------------------")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else DEFAULT))
