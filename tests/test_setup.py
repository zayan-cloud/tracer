"""Smoke tests: the project is wired up correctly and the dataset is safe."""
from pathlib import Path

from pipeline import config

ROOT = Path(__file__).resolve().parent.parent


def test_as_of_default():
    from datetime import date

    assert isinstance(config.AS_OF, date)


def test_data_is_gitignored():
    ignore = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    # Anchored to the repo root so the raw data room is excluded but web/data (derived JSON) is not.
    assert "/data/" in ignore or "/data" in ignore
    assert ".env" in ignore


def test_manifest_present_locally():
    # The dataset is local-only; skip cleanly on machines that don't have it.
    if not config.MANIFEST.exists():
        import pytest

        pytest.skip("dataset not present on this machine")
    rows = config.MANIFEST.read_text(encoding="utf-8").strip().splitlines()
    assert rows[0] == "path,bytes,sha256"
    assert len(rows) - 1 == 193
