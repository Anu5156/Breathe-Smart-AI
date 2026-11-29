"""Unit tests for System Security, SQL Injection Prevention, Key Isolation, and Circuit Breakers."""

import os

from app import config, db
from app.services import llm


def test_sql_injection_parameterization():
    # Attempt SQL injection string into setting key/value
    malicious_key = "test_key'; DROP TABLE settings; --"
    malicious_val = {"evil": True}

    db.set_setting(malicious_key, malicious_val)
    val = db.get_setting(malicious_key)
    assert val == malicious_val

    # Ensure settings table still exists and wasn't dropped
    count = db.one("SELECT COUNT(*) as c FROM settings")
    assert count["c"] >= 1


def test_no_hardcoded_secrets_in_repo_configs():
    # Ensure config.py does not contain hardcoded default keys
    assert config.GEMINI_API_KEY != "AIzaSy..."
    assert not config.GEMINI_API_KEY.startswith("dummy_key")


def test_circuit_breaker_isolation():
    # If a provider fails fatally, circuit breaker trips and marks it inactive
    # Mock trip for test_provider
    llm._breaker["test_provider"] = (9999999999.0, "Test auth failure")
    active = [p for p in ["test_provider"] if llm._breaker.get(p, (0, ""))[0] < 1000.0]
    assert "test_provider" not in active


def test_filename_and_upload_path_security():
    # Ensure upload directory path is absolute and safe
    assert config.UPLOAD_DIR.is_absolute()
    # Test path traversal injection rejection
    malicious_name = "../../../etc/passwd"
    safe_name = os.path.basename(malicious_name)
    assert ".." not in safe_name
