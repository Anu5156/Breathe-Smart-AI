"""Shared test setup.

Every test run uses its own temporary database and data cache, simulated air data (no internet needed)
and no AI calls, so tests are fast, repeatable and never touch your real data or API keys.
"""
import os
import sys
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="breathesmart-tests-"))
os.environ["BREATHESMART_TESTING"] = "1"
os.environ["BREATHESMART_DB"] = str(_TMP / "test.db")
os.environ["BREATHESMART_CACHE"] = str(_TMP / "cache")
os.environ["FORCE_SIMULATED"] = "1"
os.environ.setdefault("DEFAULT_LAT", "12.9716")
os.environ.setdefault("DEFAULT_LON", "77.5946")
os.environ.setdefault("DEFAULT_CITY", "Bengaluru")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # so "import app" works from any folder

import pytest  # noqa: E402

from app import db  # noqa: E402
from app.services import llm  # noqa: E402

db.init()


@pytest.fixture(autouse=True)
def no_ai(monkeypatch):
    """Tests check our own logic, so the AI is switched off (answers use the offline path)."""
    monkeypatch.setattr(llm, "available", lambda: False)


@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    from app.main import app
    return TestClient(app)
